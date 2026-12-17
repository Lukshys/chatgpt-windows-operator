"""Verify an explicitly enrolled OAuth owner for HTTP MCP requests."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

import anyio
import jwt
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings


SCOPE = "operator:control"
MAX_TOKEN_LIFETIME = 900


def https_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.query or parsed.fragment):
        raise ValueError("Owner enrolment requires absolute HTTPS URLs without credentials or query parameters.")


@dataclass(frozen=True)
class OwnerEnrolment:
    issuer: str
    resource: str
    jwks_url: str
    subject: str
    client_id: str

    @property
    def binding(self):
        enrolled = json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode("ascii")
        return sha256(b"windows-operator-owner-v1\0" + enrolled).hexdigest()

    @classmethod
    def load(cls, path: Path):
        with path.open("rb") as stream:
            raw = stream.read(8193)
        if len(raw) > 8192:
            raise ValueError("Owner enrolment is too large.")
        fields = json.loads(raw)
        if (not isinstance(fields, dict) or set(fields) != set(cls.__dataclass_fields__)
                or any(type(value) is not str or not 0 < len(value) <= 2048 or not value.isascii()
                       or any(ord(character) <= 32 for character in value) for value in fields.values())):
            raise ValueError("Owner enrolment is invalid.")
        enrolled = cls(**fields)
        https_url(enrolled.issuer)
        https_url(enrolled.jwks_url)
        https_url(enrolled.resource)
        return enrolled


class OwnerTokenVerifier:
    def __init__(self, path, *, get_key=None):
        self.path = path
        self.owner = OwnerEnrolment.load(path)
        if get_key is None:
            get_key = jwt.PyJWKClient(self.owner.jwks_url, lifespan=60, timeout=3).get_signing_key_from_jwt
        self.get_key = get_key
        self.limit = anyio.CapacityLimiter(4)

    @property
    def binding(self):
        return self.owner.binding

    def auth_settings(self):
        return AuthSettings(issuer_url=self.owner.issuer, resource_server_url=self.owner.resource,
                            validate_token_resource=True, required_scopes=[SCOPE])

    def current(self):
        try:
            return OwnerEnrolment.load(self.path) == self.owner
        except (OSError, ValueError):
            return False

    def request_binding(self):
        token = get_access_token()
        if (token is None or token.subject != self.owner.subject or token.client_id != self.owner.client_id
                or token.resource != self.owner.resource or SCOPE not in token.scopes
                or type(token.expires_at) is not int or not self.current()):
            return None
        return self.owner.binding, token.expires_at

    async def verify_token(self, token):
        if len(token) > 8192 or not self.current():
            return None
        return await anyio.to_thread.run_sync(self.verify, token, limiter=self.limit)

    def verify(self, token):
        owner = self.owner
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (header.get("alg") != "RS256" or header.get("typ") not in {"at+jwt", "application/at+jwt"}
                    or not isinstance(kid, str) or not 0 < len(kid) <= 256):
                return None
            claims = jwt.decode(
                token, self.get_key(token).key, algorithms=["RS256"],
                issuer=owner.issuer, audience=owner.resource, subject=owner.subject,
                options={"require": ["iss", "aud", "sub", "iat", "exp", "jti", "client_id", "scope"]},
            )
            scope = claims["scope"]
            if (claims["client_id"] != owner.client_id or claims["aud"] not in (owner.resource, [owner.resource])
                    or not isinstance(scope, str) or SCOPE not in scope.split()
                    or type(claims["exp"]) is not int or type(claims["iat"]) is not int
                    or not 0 < claims["exp"] - claims["iat"] <= MAX_TOKEN_LIFETIME
                    or not isinstance(claims["jti"], str) or not claims["jti"] or not self.current()):
                return None
            return AccessToken(token=token, client_id=owner.client_id, subject=owner.subject, scopes=[SCOPE],
                               resource=owner.resource, expires_at=claims["exp"])
        except (OSError, ValueError, TypeError, OverflowError, RecursionError, jwt.PyJWTError):
            return None
