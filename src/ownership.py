"""Window ownership evidence scoped to the standalone process."""

from contextlib import closing
import ctypes
from ctypes import wintypes as W
import sqlite3
import uuid


class WindowsOwnership:
    def __init__(self):
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        u, k = self.user, self.kernel
        u.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
        u.GetWindowThreadProcessId.restype = W.DWORD
        u.IsWindow.argtypes = [W.HWND]
        u.IsWindow.restype = W.BOOL
        u.SetPropW.argtypes = [W.HWND, W.LPCWSTR, W.HANDLE]
        u.SetPropW.restype = W.BOOL
        u.GetPropW.argtypes = [W.HWND, W.LPCWSTR]
        u.GetPropW.restype = W.HANDLE
        u.OpenInputDesktop.argtypes = [W.DWORD, W.BOOL, W.DWORD]
        u.OpenInputDesktop.restype = W.HANDLE
        u.CloseDesktop.argtypes = [W.HANDLE]
        u.GetThreadDesktop.argtypes = [W.DWORD]
        u.GetThreadDesktop.restype = W.HANDLE
        u.GetProcessWindowStation.restype = W.HANDLE
        u.GetUserObjectInformationW.argtypes = [W.HANDLE, ctypes.c_int, W.LPVOID, W.DWORD,
                                                 ctypes.POINTER(W.DWORD)]
        k.ProcessIdToSessionId.argtypes = [W.DWORD, ctypes.POINTER(W.DWORD)]
        k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
        k.OpenProcess.restype = W.HANDLE
        k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
        k.WaitForSingleObject.restype = W.DWORD
        k.GetProcessTimes.argtypes = [W.HANDLE] + [ctypes.POINTER(W.FILETIME)] * 4
        k.CloseHandle.argtypes = [W.HANDLE]
        k.GetApplicationUserModelId.argtypes = [W.HANDLE, ctypes.POINTER(W.UINT), W.LPWSTR]
        k.GetApplicationUserModelId.restype = W.LONG
        k.GetSystemTimePreciseAsFileTime.argtypes = [ctypes.POINTER(W.FILETIME)]
        k.GetSystemTimePreciseAsFileTime.restype = None
        self.window_callback = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
        u.EnumChildWindows.argtypes = [W.HWND, self.window_callback, W.LPARAM]
        u.IsWindowVisible.argtypes = [W.HWND]

    def activation_clock(self):
        stamp = W.FILETIME()
        self.kernel.GetSystemTimePreciseAsFileTime(ctypes.byref(stamp))
        return (stamp.dwHighDateTime << 32) | stamp.dwLowDateTime

    def _session(self, pid):
        session = W.DWORD()
        if not self.kernel.ProcessIdToSessionId(pid, ctypes.byref(session)):
            raise ctypes.WinError(ctypes.get_last_error())
        return session.value

    def _name(self, handle):
        result = ctypes.create_unicode_buffer(128)
        needed = W.DWORD()
        if not handle or not self.user.GetUserObjectInformationW(
            handle, 2, result, ctypes.sizeof(result), ctypes.byref(needed)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return result.value.casefold()

    def desktop(self):
        if self._name(self.user.GetProcessWindowStation()) != "winsta0":
            raise ValueError("interactive_window_station_required")
        desktop = self.user.OpenInputDesktop(0, False, 1)
        if not desktop:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            name = self._name(self.user.GetThreadDesktop(self.kernel.GetCurrentThreadId()))
            if name != "default" or name != self._name(desktop):
                raise ValueError("interactive_desktop_unverified")
            return self._session(self.kernel.GetCurrentProcessId()), name
        finally:
            self.user.CloseDesktop(desktop)

    def window(self, hwnd):
        if not self.user.IsWindow(hwnd):
            return None
        pid = W.DWORD()
        if not self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
            raise ctypes.WinError(ctypes.get_last_error())
        return self.process_identity(pid.value)

    def process_identity(self, pid, *, include_app=False):
        access = 0x1000 | (0x100000 if include_app else 0)  # QUERY_LIMITED_INFORMATION and SYNCHRONIZE
        process = self.kernel.OpenProcess(access, False, pid)
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            times = [W.FILETIME() for _ in range(4)]
            if not self.kernel.GetProcessTimes(process, *(ctypes.byref(part) for part in times)):
                raise ctypes.WinError(ctypes.get_last_error())
            creation = times[0]
            identity = (pid, (creation.dwHighDateTime << 32) | creation.dwLowDateTime, self._session(pid))
            if not include_app:
                return identity
            aumid = ctypes.create_unicode_buffer(256)
            size = W.UINT(len(aumid))
            result = self.kernel.GetApplicationUserModelId(process, ctypes.byref(size), aumid)
            # Windows may retain a terminated process object and its identity until the last handle closes.
            status = self.kernel.WaitForSingleObject(process, 0)
            if status == 0:  # WAIT_OBJECT_0
                return None
            if status != 0x102:  # WAIT_TIMEOUT means the process is still running.
                raise ctypes.WinError(ctypes.get_last_error())
            return (*identity, aumid.value.casefold() if result == 0 else None)
        finally:
            self.kernel.CloseHandle(process)

    def packaged_process(self, pid):
        try:
            return self.process_identity(pid, include_app=True)
        except OSError as error:
            if getattr(error, "winerror", None) == 87:
                return None
            raise

    def belongs_to_packaged_process(self, hwnd, expected, *, framed):
        host = self.window(hwnd)
        if self.packaged_process(expected[0]) != expected or host is None or host[2] != expected[2]:
            return False
        if not framed:
            return host == expected[:3]
        if host[0] == expected[0]:
            return False
        guests = set()
        query_failed = False

        def visit(child, _):
            nonlocal query_failed
            if self.user.IsWindowVisible(child):
                pid = W.DWORD()
                if not self.user.GetWindowThreadProcessId(child, ctypes.byref(pid)):
                    query_failed = True
                    return False
                if pid.value != host[0]:
                    guests.add(pid.value)
            return True

        callback = self.window_callback(visit)
        self.user.EnumChildWindows(hwnd, callback, 0)
        return (not query_failed and guests == {expected[0]}
                and self.window(hwnd) == host and self.packaged_process(expected[0]) == expected)

    def mark(self, hwnd, marker):
        if not self.user.SetPropW(hwnd, marker, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    def matches(self, hwnd, marker):
        return self.user.GetPropW(hwnd, marker) == 1


class CleanupEvidence:
    def __init__(self, database, windows):
        self.database = database
        self.windows = windows

    def initialize_empty(self):
        """Initialize an empty standalone ownership store."""
        session, desktop = self.windows.desktop()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS ownership_epoch (id INTEGER PRIMARY KEY CHECK(id=1), session INTEGER, desktop TEXT)")
            db.execute("""CREATE TABLE IF NOT EXISTS window_ownership (
                marker TEXT PRIMARY KEY, kind TEXT NOT NULL, hwnd INTEGER,
                pid INTEGER, process_birth INTEGER)""")
            db.execute("""CREATE TABLE IF NOT EXISTS packaged_window_owner (
                marker TEXT PRIMARY KEY, app_pid INTEGER NOT NULL, app_birth INTEGER NOT NULL,
                app_session INTEGER NOT NULL, aumid TEXT NOT NULL, framed INTEGER NOT NULL)""")
            db.execute("INSERT INTO ownership_epoch VALUES (1,?,?)", (session, desktop))

    def begin(self, kind, *, checkpoint=None):
        if kind not in {"fixture", "explorer", "editor", "app"}:
            raise ValueError("unsupported_window_owner_kind")
        marker = "WindowsOperator.Phase2." + uuid.uuid4().hex
        self.reap_closed()
        session, desktop = self.windows.desktop()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT session,desktop FROM ownership_epoch WHERE id=1").fetchone() != (session, desktop):
                raise ValueError("ownership_epoch_mismatch")
            if db.execute("SELECT COUNT(*) FROM window_ownership").fetchone()[0] >= 256:
                raise ValueError("ownership_capacity_reached")
            db.execute("INSERT INTO window_ownership(marker,kind) VALUES (?,?)", (marker, kind))
        if checkpoint is not None:
            try:
                checkpoint()
            except Exception:
                # The caller has not yet reached the OS launch operation.
                self.finish_without_new_window(marker)
                raise
        return marker

    def bind_created(self, marker, hwnd):
        """Only use a HWND proved new by the existing, authorized window opener."""
        self.bind_created_windows(marker, (hwnd,))

    def bind_process_windows(self, marker, expected_process, handles):
        """Use a direct launcher PID and creation time, never a shell broker's guess."""
        handles = tuple(handles)
        if not handles:
            return False
        return self.bind_created_windows(marker, handles, expected_process=expected_process)

    def bind_packaged_window(self, marker, hwnd, expected, *, framed, recheck):
        if not self.windows.belongs_to_packaged_process(hwnd, expected, framed=framed):
            return False
        return self.bind_created_windows(marker, (hwnd,), packaged=(*expected, int(framed)), recheck=recheck)

    def bind_created_windows(self, marker, handles, *, expected_process=None, packaged=None, recheck=None):
        """Commit the whole launch together. An empty or raced lookup stays pending."""
        handles = tuple(dict.fromkeys(handles))
        if not 1 <= len(handles) <= 40:
            raise ValueError("owned_window_set_unverified")
        session, desktop = self.windows.desktop()
        identities = [self.windows.window(hwnd) for hwnd in handles]
        if expected_process is not None and any(identity != expected_process for identity in identities):
            return False
        if any(identity is None or identity[2] != session for identity in identities):
            raise ValueError("owned_window_session_unverified")
        with closing(sqlite3.connect(self.database)) as db, db:
            if db.execute("SELECT session,desktop FROM ownership_epoch WHERE id=1").fetchone() != (session, desktop):
                raise ValueError("ownership_epoch_mismatch")
            record = db.execute("SELECT hwnd,kind FROM window_ownership WHERE marker=?", (marker,)).fetchone()
            if not record or record[0] is not None:
                raise ValueError("pending_window_intent_required")
            observed = []
            for index, (hwnd, identity) in enumerate(zip(handles, identities, strict=True)):
                tag = marker if not index else f"{marker}.{index}"
                self.windows.mark(hwnd, tag)
                if not self.windows.matches(hwnd, tag) or self.windows.window(hwnd) != identity:
                    raise ValueError("window_identity_changed")
                pid, birth, _ = identity
                observed.append((tag, record[1], hwnd, pid, birth))
            if self.windows.desktop() != (session, desktop):
                raise ValueError("interactive_desktop_changed")
            if recheck is not None and not recheck():
                return False
            # Complete native observation before taking the write lock.
            db.execute("BEGIN IMMEDIATE")
            if (db.execute("SELECT session,desktop FROM ownership_epoch WHERE id=1").fetchone() != (session, desktop)
                    or db.execute("SELECT hwnd,kind FROM window_ownership WHERE marker=?", (marker,)).fetchone() != record):
                raise ValueError("ownership_intent_changed")
            if db.execute("SELECT COUNT(*) FROM window_ownership").fetchone()[0] + len(handles) - 1 > 256:
                raise ValueError("ownership_capacity_reached")
            tag, _, hwnd, pid, birth = observed[0]
            db.execute("UPDATE window_ownership SET hwnd=?,pid=?,process_birth=? WHERE marker=?", (hwnd, pid, birth, tag))
            db.executemany("INSERT INTO window_ownership VALUES (?,?,?,?,?)", observed[1:])
            if packaged is not None:
                db.execute("INSERT INTO packaged_window_owner VALUES (?,?,?,?,?,?)", (marker, *packaged))
        return True

    def _packaged_records(self, db):
        return {row[0]: row[1:] for row in db.execute("SELECT * FROM packaged_window_owner")}

    def _packaged_process_ended(self, record):
        current = self.windows.packaged_process(record[0])
        return current is None or current[:3] != record[:3]

    def reap_closed(self):
        """Retire only records whose HWND is absent on the same interactive desktop."""
        desktop = self.windows.desktop()
        with closing(sqlite3.connect(self.database)) as db, db:
            if db.execute("SELECT session,desktop FROM ownership_epoch WHERE id=1").fetchone() != desktop:
                raise ValueError("ownership_epoch_mismatch")
            rows = db.execute(
                "SELECT marker,hwnd,pid,process_birth FROM window_ownership WHERE hwnd IS NOT NULL LIMIT 256"
            ).fetchall()
            packages = self._packaged_records(db)
            gone = [row for row in rows if self.windows.window(row[1]) is None
                    and (row[0] not in packages or self._packaged_process_ended(packages[row[0]]))]
            if self.windows.desktop() != desktop:
                raise ValueError("interactive_desktop_changed")
            if not gone:
                return 0
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT session,desktop FROM ownership_epoch WHERE id=1").fetchone() != desktop:
                raise ValueError("ownership_epoch_mismatch")
            removed = db.executemany(
                "DELETE FROM window_ownership WHERE marker=? AND hwnd=? AND pid=? AND process_birth=?", gone
            ).rowcount
            db.executemany("""DELETE FROM packaged_window_owner WHERE marker=?
                AND NOT EXISTS (SELECT 1 FROM window_ownership WHERE marker=?)""", [(row[0], row[0]) for row in gone])
            return removed

    def finish_without_new_window(self, marker):
        """Retire only an intent whose caller verified there was no new window."""
        desktop = self.windows.desktop()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT session,desktop FROM ownership_epoch WHERE id=1").fetchone() != desktop:
                raise ValueError("ownership_epoch_mismatch")
            changed = db.execute(
                "DELETE FROM window_ownership WHERE marker=? AND hwnd IS NULL", (marker,),
            ).rowcount
            if changed != 1:
                raise ValueError("pending_window_intent_required")

    def cleanup_pending(self):
        """True for a known open owned window, None for uncertainty, False if clear."""
        try:
            session, desktop = self.windows.desktop()
            with closing(sqlite3.connect(self.database.as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("BEGIN")
                epoch = db.execute("SELECT session,desktop FROM ownership_epoch WHERE id=1").fetchone()
                if epoch != (session, desktop):
                    return None
                rows = db.execute("SELECT marker,hwnd,pid,process_birth FROM window_ownership LIMIT 257").fetchall()
                if len(rows) > 256:
                    return None
                packages = self._packaged_records(db)
                if not set(packages) <= {row[0] for row in rows if row[1] is not None}:
                    return None
                known = False
                for marker, hwnd, pid, birth in rows:
                    if hwnd is None:
                        return None
                    identity = self.windows.window(hwnd)
                    packaged = packages.get(marker)
                    if identity is None:
                        if packaged and not self._packaged_process_ended(packaged):
                            return None
                        continue
                    if identity != (pid, birth, session) or not self.windows.matches(hwnd, marker):
                        return None
                    if packaged and not self.windows.belongs_to_packaged_process(
                            hwnd, packaged[:4], framed=bool(packaged[4])):
                        return None
                    known = True
                return known if self.windows.desktop() == (session, desktop) else None
        except (OSError, ValueError, sqlite3.Error):
            return None
