"""Locally signed, expiring standing grants for an enrolled owner."""

from contextlib import closing
import json
import re
import secrets
import sqlite3
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
import win32crypt

from settings import SCOPES


DOMAIN = b"windows-operator-standing-grant-v1\0"
MAX_GRANT_DAYS = 30


class StandingGrants:
    def __init__(self, control):
        self.control = control

    @staticmethod
    def event(db, app, action, revision=None):
        db.execute("INSERT INTO standing_events (app, action, grant_revision) VALUES (?, ?, ?)",
                   (app, action, revision))

    @staticmethod
    def signing_key(db):
        entry = db.execute("SELECT public, wrapped FROM standing_authority WHERE id = 1").fetchone()
        if entry:
            public, wrapped = entry
            key = Ed25519PrivateKey.from_private_bytes(win32crypt.CryptUnprotectData(wrapped, None, None, None, 1)[1])
            if key.public_key().public_bytes_raw() != public:
                raise ValueError("Local standing-grant authority changed.")
        else:
            key = Ed25519PrivateKey.generate()
            wrapped = win32crypt.CryptProtectData(key.private_bytes_raw(), "Windows Operator standing grants",
                                                None, None, None, 1)
            db.execute("INSERT INTO standing_authority VALUES (1, ?, ?)", (key.public_key().public_bytes_raw(), wrapped))
        return key

    def issue(self, app, local, binding, days):
        if type(days) is not int or not 1 <= days <= MAX_GRANT_DAYS:
            raise ValueError("Choose a standing-grant duration of 1 to 30 days.")
        if (not re.fullmatch(r"[0-9a-f]{32}", app) or not re.fullmatch(r"[0-9a-f]{64}", binding)
                or set(local) != {*SCOPES, "identity"}
                or not isinstance(local["identity"], str) or not re.fullmatch(r"[0-9a-f]{64}", local["identity"])
                or any(type(local[scope]) is not bool for scope in SCOPES)
                or local["pointer"] and not local["vision"] or not any(local[scope] for scope in SCOPES)):
            raise ValueError("Save valid application permissions before issuing a standing grant.")
        grant = {"app": app, "binding": binding, "expires": int(time.time()) + days * 86400,
                 "revision": secrets.token_hex(16), "permission": local.copy()}
        payload = json.dumps(grant, sort_keys=True, separators=(",", ":")).encode("ascii")
        with closing(self.control.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            signature = self.signing_key(db).sign(DOMAIN + payload)
            self.event(db, app, "issued", grant["revision"])
            db.execute("INSERT OR REPLACE INTO standing_grants VALUES (?, ?, ?)", (app, payload, signature))
        return grant

    def revoke(self, app):
        with closing(self.control.connect()) as db, db:
            if db.execute("DELETE FROM standing_grants WHERE app = ?", (app,)).rowcount:
                self.event(db, app, "revoked")

    @staticmethod
    def read(db, app, local, binding):
        entry = db.execute("""
            SELECT payload, signature, public FROM standing_grants CROSS JOIN standing_authority
            WHERE app = ? AND id = 1
        """, (app,)).fetchone()
        if not entry:
            return None
        payload, signature, public = entry
        try:
            if len(payload) > 2048:
                return None
            Ed25519PublicKey.from_public_bytes(public).verify(signature, DOMAIN + payload)
            grant = json.loads(payload)
            if (set(grant) != {"app", "binding", "permission", "expires", "revision"}
                    or grant["app"] != app or grant["binding"] != binding or grant["permission"] != local
                    or type(grant["expires"]) is not int or grant["expires"] <= time.time()):
                return None
            head = db.execute("""
                SELECT action, grant_revision FROM standing_events
                WHERE app = ? AND action IN ('issued', 'revoked') ORDER BY id DESC LIMIT 1
            """, (app,)).fetchone()
            if head == ("issued", grant["revision"]):
                return grant
        except (InvalidSignature, ValueError, TypeError, KeyError):
            pass
        return None

    def current(self, app, local, binding):
        try:
            with closing(self.control.connect()) as db:
                return self.read(db, app, local, binding)
        except sqlite3.Error:
            return None

    def record_lease(self, app, local, binding, expected):
        try:
            with closing(self.control.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if self.control.latest(db)[1] or self.read(db, app, local, binding) != expected:
                    return False
                self.event(db, app, "leased", expected["revision"])
                return True
        except sqlite3.Error:
            return False
