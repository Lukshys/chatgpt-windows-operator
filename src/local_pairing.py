"""Pair one ChatGPT connector on the Windows loopback interface."""

from contextlib import closing
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import re
from secrets import token_hex, token_urlsafe
import sqlite3
import socket
import time
from urllib.parse import urlsplit

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import (AccessToken, AuthorizationCode, AuthorizeError, RefreshToken,
                                      RegistrationError, TokenError, construct_redirect_uri)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.responses import JSONResponse
from starlette.routing import Route
import win32crypt

from owner_auth import SCOPE
from ownership import WindowsOwnership
from session import ordinary_operator_token
from win_primitives import native


PORT = 8765
ARM_SECONDS = 600
ACCESS_SECONDS = 900
PAIR_SECONDS = 30 * 86400
SCOPES = [SCOPE, "offline_access"]
TUNNEL = re.compile(r"tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}")


def listener_port(control):
    """Choose once per profile so a linked connector can refresh after restart."""
    with closing(control.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS owner_listener (id INTEGER PRIMARY KEY CHECK(id = 1), port INTEGER NOT NULL)")
        saved = db.execute("SELECT port FROM owner_listener WHERE id = 1").fetchone()
        if saved:
            return saved[0]
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            db.execute("INSERT INTO owner_listener VALUES (1, ?)", (port,))
        return port


def digest(token):
    return sha256(token.encode("ascii")).hexdigest()


def callback_allowed(value):
    url = urlsplit(str(value))
    return (url.scheme == "https" and url.netloc in {"chatgpt.com", "chat.openai.com"}
            and re.fullmatch(r"/connector/oauth/[A-Za-z0-9_-]+|/connector_platform_oauth_redirect", url.path)
            and not url.query and not url.fragment)


def approve_pairing():
    if not ordinary_operator_token():
        return False
    desktop = WindowsOwnership()
    before = desktop.desktop()
    dialog = native(c.WinDLL("user32"), "MessageBoxW", c.c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT)
    prompt = ("Pair the ChatGPT connection you are setting up now?\n\n"
              "The paired connection can request only apps you explicitly allow. "
              "Standing access requires a separate signed permission for each app.")
    return dialog(None, prompt, "Windows Operator - pair ChatGPT", 0x50121) == 1 and desktop.desktop() == before


class LocalPairing:
    """A single revocable OAuth link. Windows account ownership supplies consent."""

    def __init__(self, control, tunnel, *, port=PORT, arm=False, consent=approve_pairing):
        if not TUNNEL.fullmatch(tunnel):
            raise ValueError("A dedicated Secure MCP Tunnel is required.")
        self.control = control
        self.tunnel_resource = "https://api.openai.com/v1/mcp/" + tunnel
        self.origin = f"http://127.0.0.1:{port}"
        self.resource = self.origin + "/mcp"
        self.armed_until = time.monotonic() + ARM_SECONDS if arm else 0
        self.consent = consent
        self.pending = {}
        self.codes = {}
        with closing(control.connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS owner_pair (
                    id INTEGER PRIMARY KEY CHECK(id = 1), resource TEXT NOT NULL, binding TEXT NOT NULL,
                    client BLOB NOT NULL, expires INTEGER NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS owner_tokens (
                    kind TEXT PRIMARY KEY CHECK(kind IN ('access','refresh')), digest TEXT NOT NULL,
                    expires INTEGER NOT NULL, scope TEXT NOT NULL, binding TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS owner_events (
                    id INTEGER PRIMARY KEY, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    action TEXT NOT NULL CHECK(action IN ('paired','revoked'))
                )
            """)

    def auth_settings(self):
        return AuthSettings(issuer_url=self.origin, resource_server_url=self.resource, validate_token_resource=True,
                            required_scopes=[SCOPE], revocation_options=RevocationOptions(enabled=True),
                            client_registration_options=ClientRegistrationOptions(enabled=True, valid_scopes=SCOPES,
                                                                                  default_scopes=SCOPES))

    def discovery_routes(self):
        # Keep the exact issuer and endpoint values across the tunnel metadata rewrite.
        async def issuer(request):
            return JSONResponse({
                "issuer": self.origin,
                "authorization_endpoint": self.origin + "/authorize",
                "token_endpoint": self.origin + "/token",
                "registration_endpoint": self.origin + "/register",
                "revocation_endpoint": self.origin + "/revoke",
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "token_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
                "revocation_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
                "code_challenge_methods_supported": ["S256"],
                "scopes_supported": SCOPES,
            })

        async def resource(request):
            return JSONResponse({"resource": self.resource, "authorization_servers": [self.origin],
                                 "scopes_supported": [SCOPE], "bearer_methods_supported": ["header"]})

        return [Route("/.well-known/oauth-authorization-server", issuer),
                Route("/.well-known/oauth-protected-resource/mcp", resource),
                Route("/.well-known/oauth-protected-resource", resource)]

    def http_app(self, mcp):
        from starlette.middleware.trustedhost import TrustedHostMiddleware

        app = mcp.streamable_http_app()
        app.routes[:0] = self.discovery_routes()
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
        return app

    def pair(self, db):
        return db.execute("SELECT binding, client, expires FROM owner_pair WHERE resource = ? AND expires > ?",
                          (self.tunnel_resource, time.time())).fetchone()

    @property
    def binding(self):
        try:
            with closing(self.control.connect()) as db:
                active = self.pair(db)
                return active[0] if active else None
        except sqlite3.Error:
            return None

    def current(self):
        return self.binding is not None

    def request_binding(self):
        token = get_access_token()
        if (token is None or token.subject != self.binding or token.resource != self.resource
                or SCOPE not in token.scopes or type(token.expires_at) is not int):
            return None
        return token.subject, token.expires_at

    @staticmethod
    def from_local(blob):
        return OAuthClientInformationFull.model_validate_json(win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1])

    async def get_client(self, client_id):
        candidate = self.pending.get(client_id)
        if candidate is not None and self.armed_until > time.monotonic():
            return candidate
        with closing(self.control.connect()) as db:
            pair = self.pair(db)
            if pair:
                client = self.from_local(pair[1])
                if client.client_id == client_id:
                    return client
        return None

    async def register_client(self, client_info):
        if self.armed_until <= time.monotonic() or len(self.pending) >= 8:
            raise RegistrationError("unapproved_software_statement", "Start pairing in Windows Setup first.")
        if (not client_info.redirect_uris or len(client_info.redirect_uris) > 4
                or not all(callback_allowed(uri) for uri in client_info.redirect_uris)):
            raise RegistrationError("invalid_redirect_uri", "Only ChatGPT connection callbacks are accepted.")
        self.pending[client_info.client_id] = client_info

    async def authorize(self, client, params):
        if (self.armed_until <= time.monotonic() or self.pending.get(client.client_id) != client
                or not re.fullmatch(r"[A-Za-z0-9_-]{43}", params.code_challenge)
                or not params.state or not callback_allowed(params.redirect_uri)
                or params.resource not in {self.tunnel_resource, self.resource}
                or SCOPE not in (params.scopes or ()) or not set(params.scopes).issubset(SCOPES)):
            raise AuthorizeError("access_denied", "Start an approved pairing in Windows Setup.")
        deadline = self.armed_until
        self.armed_until = 0
        try:
            approved = await anyio.to_thread.run_sync(self.consent)
        except (OSError, RuntimeError, ValueError):
            approved = False
        if not approved or time.monotonic() >= deadline:
            raise AuthorizeError("access_denied", "The local owner did not approve the connection.")
        binding = token_hex(32)
        expires = int(time.time()) + PAIR_SECONDS
        wrapped = win32crypt.CryptProtectData(client.model_dump_json().encode(), "Windows Operator ChatGPT connection",
                                            None, None, None, 1)
        with closing(self.control.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if self.control.latest(db)[1]:
                raise AuthorizeError("access_denied", "Restore control locally before pairing.")
            db.execute("DELETE FROM owner_tokens")
            db.execute("INSERT OR REPLACE INTO owner_pair VALUES (1, ?, ?, ?, ?)",
                       (self.tunnel_resource, binding, wrapped, expires))
            db.execute("INSERT INTO owner_events (action) VALUES ('paired')")
        self.pending.clear()
        self.codes.clear()
        code = token_urlsafe(32)
        self.codes[digest(code)] = AuthorizationCode(
            code=code, scopes=params.scopes, expires_at=time.time() + 90, client_id=client.client_id,
            code_challenge=params.code_challenge, redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly, resource=self.resource,
            subject=binding)
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    async def load_authorization_code(self, client, authorization_code):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", authorization_code):
            return None
        code = self.codes.get(digest(authorization_code))
        return code if code and code.client_id == client.client_id and code.subject == self.binding else None

    async def exchange_authorization_code(self, client, authorization_code):
        code = self.codes.pop(digest(authorization_code.code), None)
        if code is None or code.expires_at <= time.time():
            raise TokenError("invalid_grant")
        return self.issue(code.subject, code.scopes)

    def issue(self, binding, scopes, refresh=None):
        with closing(self.control.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            active = self.pair(db)
            if active is None or active[0] != binding:
                raise TokenError("invalid_grant")
            if refresh and not self.token_row(db, "refresh", refresh):
                raise TokenError("invalid_grant")
            db.execute("DELETE FROM owner_tokens")
            now = int(time.time())
            access = token_urlsafe(32)
            next_refresh = token_urlsafe(32) if "offline_access" in scopes else None
            lifetime = min(ACCESS_SECONDS, active[2] - now)
            scope = " ".join(scopes)
            db.execute("INSERT INTO owner_tokens VALUES ('access', ?, ?, ?, ?)",
                       (digest(access), now + lifetime, scope, binding))
            if next_refresh:
                db.execute("INSERT INTO owner_tokens VALUES ('refresh', ?, ?, ?, ?)",
                           (digest(next_refresh), active[2], scope, binding))
            return OAuthToken(access_token=access, token_type="Bearer", expires_in=lifetime,
                              refresh_token=next_refresh, scope=scope)

    def token_row(self, db, kind, token):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            return None
        active = self.pair(db)
        if active is None:
            return None
        row = db.execute("""SELECT expires, scope FROM owner_tokens
                            WHERE kind = ? AND digest = ? AND binding = ? AND expires > ?""",
                         (kind, digest(token), active[0], time.time())).fetchone()
        return (active, row) if row else None

    async def load_access_token(self, token):
        with closing(self.control.connect()) as db:
            found = self.token_row(db, "access", token)
            if found:
                active, (expires, scope) = found
                return AccessToken(token=token, client_id=self.from_local(active[1]).client_id,
                                   scopes=scope.split(), expires_at=expires, subject=active[0], resource=self.resource)
        return None

    async def load_refresh_token(self, client, refresh_token):
        with closing(self.control.connect()) as db:
            found = self.token_row(db, "refresh", refresh_token)
            if found:
                active, (expires, scope) = found
                if self.from_local(active[1]).client_id == client.client_id:
                    return RefreshToken(token=refresh_token, client_id=client.client_id, expires_at=expires,
                                        scopes=scope.split(), resource=self.resource, subject=active[0])
        return None

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        return self.issue(refresh_token.subject, scopes, refresh=refresh_token.token)

    async def revoke_token(self, token):
        self.revoke(expected=token.subject)

    def revoke(self, *, expected=None):
        with closing(self.control.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            active = self.pair(db)
            if expected is not None and (active is None or active[0] != expected):
                return
            db.execute("DELETE FROM owner_pair")
            db.execute("DELETE FROM owner_tokens")
            db.execute("INSERT INTO owner_events (action) VALUES ('revoked')")
