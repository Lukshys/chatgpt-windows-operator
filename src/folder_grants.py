"""Signed folder permissions with a separate local audit and recovery store."""

from contextlib import closing
import json
from pathlib import Path
import re
from secrets import token_hex
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
import win32crypt

from folder_paths import local_root, pin_directory
from standing_grants import StandingGrants


DOMAIN = b"windows-operator-folder-grant-v1\0"
ALIAS = re.compile(r"[a-z][a-z0-9-]{0,31}")
BINDING = re.compile(r"[a-f0-9]{64}")
SCOPES = ("browse", "read", "create", "edit", "copy", "move", "explore", "open")


class FolderGrants:
    def __init__(self, control):
        self.control = control
        self.profile = control.path.parent
        with closing(control.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS folder_grants (
                alias TEXT PRIMARY KEY, payload BLOB NOT NULL, signature BLOB NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS folder_permissions (
                id INTEGER PRIMARY KEY, alias TEXT NOT NULL, revision TEXT NOT NULL, action TEXT NOT NULL,
                at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("""CREATE TABLE IF NOT EXISTS folder_receipts (
                id TEXT PRIMARY KEY, alias TEXT NOT NULL, operation TEXT NOT NULL, state TEXT NOT NULL,
                at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("""CREATE TABLE IF NOT EXISTS folder_backups (
                id TEXT PRIMARY KEY, alias TEXT NOT NULL, folder_identity TEXT NOT NULL, path TEXT NOT NULL,
                contents BLOB NOT NULL, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

    def issue(self, alias, directory, scopes, binding, days):
        if (not ALIAS.fullmatch(alias) or not BINDING.fullmatch(binding) or not scopes
                or not set(scopes) <= set(SCOPES) or type(days) is not int or not 1 <= days <= 30):
            raise ValueError("invalid_folder_permission")
        path = local_root(directory, self.profile)
        with pin_directory(path) as identity:
            entry = {"alias": alias, "path": str(path), "identity": list(identity), "scopes": sorted(set(scopes)),
                     "binding": binding, "expiry": int(time.time()) + days * 86400, "revision": token_hex(16)}
        payload = json.dumps(entry, sort_keys=True, separators=(",", ":")).encode("utf-8")
        with closing(self.control.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if self.control.latest(db)[1]:
                raise ValueError("emergency_stopped")
            if db.execute("SELECT COUNT(*) FROM folder_grants WHERE alias != ?", (alias,)).fetchone()[0] >= 24:
                raise ValueError("folder_permission_limit")
            signature = StandingGrants.signing_key(db).sign(DOMAIN + payload)
            db.execute("INSERT OR REPLACE INTO folder_grants VALUES (?, ?, ?)", (alias, payload, signature))
            db.execute("INSERT INTO folder_permissions (alias, revision, action) VALUES (?, ?, 'issued')",
                       (alias, entry["revision"]))
        return entry

    def revoke(self, alias):
        with closing(self.control.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("DELETE FROM folder_grants WHERE alias = ?", (alias,)).rowcount:
                db.execute("INSERT INTO folder_permissions (alias, revision, action) VALUES (?, '', 'revoked')",
                           (alias,))

    def aliases(self):
        with closing(self.control.connect()) as db:
            return [row[0] for row in db.execute("SELECT alias FROM folder_grants ORDER BY alias")]

    def get(self, alias, binding, *, capability=None):
        if not ALIAS.fullmatch(alias):
            raise ValueError("folder_grant_unavailable")
        with closing(self.control.connect()) as db:
            stop = self.control.latest(db)
            if stop[1]:
                raise ValueError("emergency_stopped")
            entry = db.execute("""SELECT payload, signature, public FROM folder_grants CROSS JOIN standing_authority
                                WHERE alias = ? AND standing_authority.id = 1""", (alias,)).fetchone()
            head = db.execute("""SELECT revision, action FROM folder_permissions WHERE alias = ?
                               ORDER BY id DESC LIMIT 1""", (alias,)).fetchone()
        if not entry:
            raise ValueError("folder_grant_unavailable")
        raw, sig, public = entry
        try:
            if len(raw) > 4096:
                raise ValueError("folder_grant_unavailable")
            Ed25519PublicKey.from_public_bytes(public).verify(sig, DOMAIN + raw)
            grant = json.loads(raw)
        except (InvalidSignature, ValueError, TypeError):
            raise ValueError("folder_grant_unavailable") from None
        if (grant["alias"] != alias or grant["binding"] != binding or grant["expiry"] <= time.time()
                or head != (grant["revision"], "issued") or capability and capability not in grant["scopes"]):
            raise ValueError("folder_grant_unavailable")
        return grant, stop

    def receipt(self, alias, operation):
        identifier = token_hex(16)
        with closing(self.control.connect()) as db, db:
            db.execute("INSERT INTO folder_receipts (id, alias, operation, state) VALUES (?, ?, ?, 'started')",
                       (identifier, alias, operation))
        return identifier

    def complete(self, identifier, state):
        with closing(self.control.connect()) as db, db:
            db.execute("UPDATE folder_receipts SET state = ? WHERE id = ?", (state, identifier))

    def save_backup(self, grant, relative, contents):
        identifier = token_hex(16)
        wrapped = win32crypt.CryptProtectData(contents, "Windows Operator file backup", None, None, None, 1)
        with closing(self.control.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM folder_backups WHERE alias = ?", (grant["alias"],)).fetchone()[0] >= 64:
                raise ValueError("folder_backup_limit")
            db.execute("INSERT INTO folder_backups (id, alias, folder_identity, path, contents) VALUES (?, ?, ?, ?, ?)",
                       (identifier, grant["alias"], json.dumps(grant["identity"]), relative, wrapped))
        return identifier

    def load_backup(self, grant, relative, identifier):
        with closing(self.control.connect()) as db:
            row = db.execute("""SELECT contents FROM folder_backups
                             WHERE id = ? AND alias = ? AND folder_identity = ? AND path = ?""",
                             (identifier, grant["alias"], json.dumps(grant["identity"]), relative)).fetchone()
        if not row:
            raise ValueError("folder_backup_unavailable")
        return win32crypt.CryptUnprotectData(row[0], None, None, None, 1)[1]

    def root(self, grant):
        return local_root(Path(grant["path"]), self.profile)
