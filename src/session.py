"""One locally approved, time-limited Windows application session."""

from contextlib import closing
import ctypes as c
from ctypes import wintypes as w
import re
from secrets import token_hex
import threading
import time

from activity import Activity
from catalog import app_fingerprint
from native_backend import Windows, send_input
from ownership import CleanupEvidence, WindowsOwnership
from settings import identity_matches
from win_primitives import native, physical_pixels
from window_core import KEYS, OPERATIONS, POINTER, Rejected, WindowTask


SAFE_KEYS = KEYS.keys() | {"CTRL+A", "CTRL+C", "CTRL+F", "CTRL+S", "CTRL+V", "CTRL+TAB", "CTRL+SHIFT+TAB",
                          "CTRL+HOME", "CTRL+END", "SHIFT+TAB", "CTRL+Z"}
LEASE_SECONDS = 180


def ordinary_operator_token():
    import win32api
    import win32con
    import win32security as security

    with closing(security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)) as token:
        get = security.GetTokenInformation
        integrity, _ = get(token, security.TokenIntegrityLevel)
        level = integrity.GetSubAuthority(integrity.GetSubAuthorityCount() - 1)
        return (level == 0x2000 and not get(token, security.TokenElevation)
                and not get(token, security.TokenUIAccess) and bool(get(token, security.TokenSessionId)))


class NativePolicy:
    def __init__(self, selected, row, fingerprint, operations=OPERATIONS - {"inspect", "read_focused_text", "dialogs"}, *, mode="together"):
        self.mode = mode
        self.expires = 0.0
        self.operations = operations
        app = row["AppID"]
        label = row["Name"]
        identity = {"family": row["family"]} if "family" in row else {"path": row["path"], "sha256": fingerprint}
        self.apps = {app: identity}
        self.names = {app: label}
        self.catalog = {selected: {"Name": label, "AppID": app}}

    def get(self, grant_id, mode):
        if grant_id != "local-application-session" or mode != self.mode or time.time() >= self.expires:
            raise Rejected("local_application_grant_unavailable")
        return {"apps": self.apps, "expires": self.expires, "allow_takeover": True,
                "operations": self.operations}

    def consume(self, grant_id, mode):
        self.get(grant_id, mode)


def approve_on_desktop(target, identity, scopes, duration):
    user32 = c.WinDLL("user32", use_last_error=True)
    dialog = native(user32, "MessageBoxW", c.c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT)
    message = (f"Allow one application session for {target} for up to {duration} seconds?\n\n"
               f"Installed identity: {identity}\n\n"
               f"Permitted: {', '.join(scopes)}.\n\n"
               "Window images go to the connected client when vision is enabled. Stay at this desktop. "
               "Press a physical key, click, or move the mouse deliberately to take over. Choose Cancel to decline.")
    if dialog(None, message, "Windows Operator - application permission", 0x50121) != 1:
        raise Rejected("local_owner_approval_declined")


class ExclusiveSession:
    """Do not share native input ownership with another candidate in this session."""

    def __init__(self):
        kernel = c.WinDLL("kernel32", use_last_error=True)
        make = native(kernel, "CreateEventW", w.HANDLE, c.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR)
        self.close_handle = native(kernel, "CloseHandle", w.BOOL, w.HANDLE)
        self.handle = make(None, True, False, r"Local\WindowsOperator.Input")
        opened_existing = c.get_last_error() == 183
        if not self.handle or opened_existing:
            self.close()
            raise Rejected("native_session_busy_or_unavailable")

    def close(self):
        if self.handle:
            self.close_handle(self.handle)
            self.handle = None


class NativeSession:
    def __init__(self, selected, row, workspace, *, scopes, duration, revoked, standing=False):
        if not ordinary_operator_token():
            raise Rejected("standard_interactive_windows_token_required")
        self.observer = WindowsOwnership()
        self.epoch = self.observer.desktop()
        self.revoked = revoked
        self.approved_row, self.approved_scopes = row, scopes
        self.mode = "standing" if standing else "together"
        operations = {"discover", "launch", "windows", "bind", "focus", "switch"}
        if scopes["vision"]:
            operations.add("capture")
            if not standing:
                operations.add("inspect")
                if scopes.get("read_text"):
                    operations.add("read_focused_text")
                if scopes.get("dialogs"):
                    operations.add("dialogs")
        if scopes["pointer"] and scopes["vision"]:
            operations.update(POINTER)
        if scopes["keyboard"]:
            operations.update({"type", "type_keyboard", "keys"})
        if app_fingerprint(row) != scopes["identity"]:
            raise Rejected("approved_application_identity_changed")
        self.policy = NativePolicy(selected, row, scopes["identity"], operations, mode=self.mode)
        labels = ["start and focus"]
        labels.extend(label for name, label in (("vision", "window vision"), ("pointer", "mouse"),
                                                ("keyboard", "keyboard")) if scopes[name])
        if "read_focused_text" in operations:
            labels.append("read focused editable text")
        if "dialogs" in operations:
            labels.append("owned dialogs")
        self.verify_desktop()
        if not standing:
            approve_on_desktop(row["Name"], row.get("path", row["AppID"]), labels, duration)
        if app_fingerprint(row) != scopes["identity"]:
            raise Rejected("approved_application_identity_changed")
        self.verify_desktop()
        self.exclusive = ExclusiveSession()
        try:
            self.ownership = CleanupEvidence(workspace / "ownership.sqlite3", self.observer)
            self.ownership.initialize_empty()
            self.windows = Windows(self.checkpoint, self.policy, self.observer, self.emit)
            self.task = WindowTask(self.windows, self.policy, dpi=physical_pixels, emit=self.emit)
            self.task.ownership = self.ownership
            self.lock = threading.RLock()
            self.stopped = threading.Event()
            self.active = self.spent = False
            self.lease = None
            self.deadline = time.monotonic() + duration
            self.policy.expires = time.time() + duration
            self.timer = threading.Timer(duration, self.stop)
            self.timer.daemon = True
            self.timer.start()
        except BaseException:
            self.exclusive.close()
            raise

    def verify_desktop(self):
        if self.revoked() or not identity_matches(self.approved_row, self.approved_scopes):
            raise Rejected("local_application_permission_revoked")
        self.verify_interactive_desktop()

    def verify_interactive_desktop(self):
        try:
            if self.observer.desktop() == self.epoch:
                return
        except (OSError, ValueError):
            pass
        raise Rejected("interactive_desktop_changed")

    def checkpoint(self):
        if self.stopped.is_set() or not self.active or time.monotonic() >= self.deadline:
            raise Rejected("native_session_stopped_or_expired")
        self.verify_desktop()
        self.task.activity.checkpoint()

    def emit(self, events):
        # Releasing a button/key already held by the controller is its cleanup path.
        # Fresh position events, button presses and keys must pass the live guard.
        if all((message.kind == 0 and message.event.mouse.flags in {4, 16}) or
               (message.kind == 1 and message.event.keyboard.flags & 2) for message in events):
            self.verify_interactive_desktop()
        else:
            self.checkpoint()
        return send_input(events)

    def acquire(self, *, activity=None):
        with self.lock:
            if self.active or self.spent or self.stopped.is_set() or time.time() >= self.policy.expires:
                if activity is not None:
                    activity.close()
                raise Rejected("one_local_approval_required_per_session")
            try:
                self.task.activity = activity
                self.verify_desktop()
                self.spent = True
                self.lease = token_hex(16)
                if self.task.activity is None:
                    self.task.activity = Activity(deliberate_mouse_override=True)
                self.task.activity.checkpoint()
                ticket = self.task.begin(self.lease, "local-application-session", self.mode, takeover=True)
                self.active = True
                monitor = threading.Thread(target=self.monitor, daemon=True)
                monitor.start()
                return ticket
            except BaseException:
                self.stop()
                raise

    def monitor(self):
        while not self.stopped.wait(0.15):
            activity = self.task.activity
            if not activity or activity.changed or not activity.available:
                break
            try:
                self.verify_desktop()
            except Rejected:
                break
        self.stop()

    def check_ticket(self, ticket):
        if not self.task.authorized(self.lease, ticket):
            raise Rejected("native_session_denied")
        self.checkpoint()

    def operate(self, ticket, request):
        with self.lock:
            self.check_ticket(ticket)
            if request.get("operation") == "keys":
                proposed = request.get("keys")
                if not isinstance(proposed, str) or proposed not in SAFE_KEYS:
                    raise Rejected("keyboard_shortcut_not_approved")
            result = self.task.execute(request, self.checkpoint)
            self.check_ticket(ticket)
            return result

    def request_stop(self):
        self.stopped.set()

    def stop(self):
        self.request_stop()
        with self.lock:
            self.active = False
            self.policy.expires = 0
            self.lease = None
            if self.timer:
                self.timer.cancel()
                self.timer = None
            try:
                self.task.clear()
            finally:
                self.exclusive.close()

    def release(self, ticket):
        with self.lock:
            if not self.task.authorized(self.lease, ticket):
                raise Rejected("native_session_denied")
            self.stop()

    def end_for_switch(self, ticket, destination):
        with self.lock:
            if self.mode != "standing":
                raise Rejected("standing_session_required_to_switch_app")
            self.check_ticket(ticket)
            if destination in self.policy.catalog:
                raise Rejected("select_a_different_app_to_switch")
            activity, self.task.activity = self.task.activity, None
            try:
                self.stop()
            except BaseException:
                activity.close()
                raise
            return activity

    def status(self):
        return {"active": self.active and not self.stopped.is_set() and not self.revoked(),
                "requires_local_confirmation": self.mode == "together",
                "mode": self.mode}


def public_reason(error):
    if isinstance(error, Rejected) and re.fullmatch(r"[a-z0-9_]{1,80}", str(error)):
        return str(error)
    return "windows_operation_unavailable"
