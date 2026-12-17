"""Durable emergency stop and its audit trail for one Windows profile."""

from contextlib import closing
import sqlite3


DATABASE_FILES = ("control.sqlite3", "control.sqlite3-journal")


class ControlState:
    def __init__(self, root):
        self.path = root / DATABASE_FILES[0]
        new = not self.path.exists()
        try:
            with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if not new:
                    self.latest(db)
                db.execute("""
                    CREATE TABLE IF NOT EXISTS control_events (
                        revision INTEGER PRIMARY KEY,
                        at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        source TEXT NOT NULL CHECK(source IN ('setup', 'mcp')),
                        stopped INTEGER NOT NULL CHECK(stopped IN (0, 1))
                    )
                """)
                db.execute("""
                    CREATE TABLE IF NOT EXISTS standing_authority (
                        id INTEGER PRIMARY KEY CHECK(id = 1), public BLOB NOT NULL, wrapped BLOB NOT NULL
                    )
                """)
                db.execute("""
                    CREATE TABLE IF NOT EXISTS standing_grants (
                        app TEXT PRIMARY KEY, payload BLOB NOT NULL, signature BLOB NOT NULL
                    )
                """)
                db.execute("""
                    CREATE TABLE IF NOT EXISTS standing_events (
                        id INTEGER PRIMARY KEY, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        app TEXT NOT NULL, action TEXT NOT NULL CHECK(action IN ('issued', 'revoked', 'leased')),
                        grant_revision TEXT
                    )
                """)
        except sqlite3.Error as error:
            raise RuntimeError("Operator control state is unavailable.") from error
        self.read()

    def connect(self):
        # Never recreate a missing state file during a live session.
        return sqlite3.connect(self.path.absolute().as_uri() + "?mode=rw", uri=True, timeout=0.2)

    @staticmethod
    def latest(db):
        event = db.execute("SELECT revision, stopped FROM control_events ORDER BY revision DESC LIMIT 1").fetchone()
        return (event[0], bool(event[1])) if event else (0, False)

    def read(self):
        try:
            with closing(self.connect()) as db:
                return self.latest(db)
        except sqlite3.Error as error:
            raise RuntimeError("Emergency stop state is unavailable.") from error

    def record(self, source, stopped, *, expected=None):
        try:
            with closing(self.connect()) as db:
                db.execute("PRAGMA synchronous = FULL")
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if expected is not None and self.latest(db) != (expected, True):
                        return False
                    db.execute("INSERT INTO control_events (source, stopped) VALUES (?, ?)", (source, stopped))
                return True
        except sqlite3.Error as error:
            raise RuntimeError("Emergency stop state is unavailable.") from error

    def stop(self, *, source):
        self.record(source, True)

    def reset(self, revision):
        return self.record("setup", False, expected=revision)
