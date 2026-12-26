"""Win32 application-window adapter. No desktop or shell pointer surface."""

import ctypes as c
from contextlib import closing
from ctypes import wintypes as w
import json
import os
import re
from pathlib import Path
import subprocess
import sys

from catalog import InstalledApplicationCatalog
from win_primitives import INPUT_MARKER, app_identity_matches, image_identity, native, ordinary_user_process
from window_core import Event, Input, Mouse, Rejected


UIA_INSPECT = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,WindowsBase,System.Web.Extensions
$refs = @([Windows.Automation.AutomationElement].Assembly.Location,
          [Windows.Automation.ControlType].Assembly.Location,
          [Windows.Point].Assembly.Location,
          [Web.Script.Serialization.JavaScriptSerializer].Assembly.Location)
Add-Type -Path $env:WINDOWS_OPERATOR_UIA_SOURCE -ReferencedAssemblies $refs
$handle = [long]$env:WINDOWS_OPERATOR_UIA_HWND
$processId = [int]$env:WINDOWS_OPERATOR_UIA_PID
if ($env:WINDOWS_OPERATOR_UIA_READ -eq '1') {
    [WindowAccessibility]::ReadFocusedText($handle, $processId)
} else {
    [WindowAccessibility]::Inspect($handle, $processId, $env:WINDOWS_OPERATOR_UIA_POINTS -eq '1')
}
"""


def send_input(messages):
    items = (Input * len(messages))(*messages)
    send = native(c.WinDLL("user32", use_last_error=True), "SendInput", w.UINT,
                  w.UINT, c.POINTER(Input), c.c_int)
    return send(len(items), items, c.sizeof(Input))


class Windows(InstalledApplicationCatalog):
    def __init__(self, interactive, policy, observer, emit):
        super().__init__()
        import win32gui
        import win32process

        self.gui, self.process = win32gui, win32process
        self.policy, self.observer = policy, observer
        self.interactive, self.emit = interactive, emit

    def catalog(self):
        return self.policy.catalog

    def approved_process(self, pid, image, apps):
        if not ordinary_user_process(pid, image[0]):
            return False
        for app, specification in apps.items():
            if not app_identity_matches(specification, *image[:2]):
                continue
            if "family" not in specification:
                return not image[1]
            live = self.observer.packaged_process(pid)
            if live and live[1] == image[2] and live[3] == app.casefold():
                return True
        return False

    def window_label(self, target):
        image, pid = (target[6], target[5]) if len(target) == 7 else (target[4], target[1])
        for key, specification in self.policy.apps.items():
            if self.approved_process(pid, image, {key: specification}):
                return self.policy.names[key]
        raise Rejected("window_identity_changed")


    def launch(self, aumid, spec):
        import win32con
        import win32file

        if "path" not in spec:
            raise Rejected("packaged_activation_required")
        path = spec["path"]
        # Hold a read-only, non-delete share while validating and creating the process.
        with closing(win32file.CreateFile(path, win32con.GENERIC_READ, win32con.FILE_SHARE_READ,
                                         None, win32con.OPEN_EXISTING, 0, None)):
            if not app_identity_matches(spec, path, ""):
                raise Rejected("launch_image_changed")
            self.interactive()
            return subprocess.Popen([path], executable=path, shell=False, cwd=self.system, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def launch_packaged(self, aumid, spec):
        from packaged_app_launch import activate

        if not aumid.casefold().startswith(spec["family"].casefold() + "!"):
            raise Rejected("launch_app_identity_mismatch")
        try:
            return activate(aumid)
        except OSError as exc:
            # A failed result is not permission to try a second activation.
            raise Rejected("packaged_activation_unverified") from exc

    def identity(self, hwnd, apps, *, allow_dialog=True):
        g = self.gui
        if (not g.IsWindow(hwnd) or not g.IsWindowVisible(hwnd)
                or g.GetAncestor(hwnd, 2) != hwnd):
            return None
        cloaked = w.DWORD()
        dwm = native(c.WinDLL("dwmapi"), "DwmGetWindowAttribute", w.LONG,
                     w.HWND, w.DWORD, w.LPVOID, w.DWORD)
        if dwm(hwnd, 14, c.byref(cloaked), c.sizeof(cloaked)) != 0 or cloaked.value:
            return None
        thread, pid = self.process.GetWindowThreadProcessId(hwnd)
        image = image_identity(pid)
        if not image:
            return None
        window_class = g.GetClassName(hwnd)
        owner = g.GetWindow(hwnd, 4)  # GW_OWNER
        if owner:
            if (not allow_dialog or "dialogs" not in self.policy.operations
                    or not g.GetWindowLong(hwnd, -16) & 0x80000000  # WS_POPUP
                    or g.IsWindowEnabled(owner)
                    or tuple(self.process.GetWindowThreadProcessId(owner)) != (thread, pid)):
                return None
            parent = self.identity(owner, apps, allow_dialog=False)
            if parent is None or len(parent) != 5 or parent[4] != image:
                return None
            return hwnd, pid, thread, window_class, image, parent
        if window_class == "#32770":
            return None
        framed = (window_class == "ApplicationFrameWindow" and
                  os.path.normcase(image[0]) == os.path.normcase(str(self.system / "ApplicationFrameHost.exe")))
        if not apps or not ordinary_user_process(pid, image[0]):
            return None
        if not framed and self.approved_process(pid, image, apps):
            return hwnd, pid, thread, window_class, image
        if not framed:
            return None
        guests = set()

        def inspect(child, _):
            if g.IsWindowVisible(child):
                _, guest_pid = self.process.GetWindowThreadProcessId(child)
                if guest_pid != pid:
                    guests.add(guest_pid)

        g.EnumChildWindows(hwnd, inspect, None)
        if len(guests) != 1:
            return None
        guest_pid = guests.pop()
        guest = image_identity(guest_pid)
        if guest and guest[1] and self.approved_process(guest_pid, guest, apps):
            return hwnd, pid, thread, window_class, image, guest_pid, guest
        return None

    def windows(self, apps):
        result = {}

        def inspect(hwnd, _):
            if len(result) < 40:
                identity = self.identity(hwnd, apps)
                if identity:
                    result[f"{hwnd}:{identity[1]}"] = identity

        self.gui.EnumWindows(inspect, None)
        return {wid: target for wid, target in result.items()
                if len(target) != 6 or result.get(f"{target[5][0]}:{target[5][1]}") == target[5]}

    def bounds(self, hwnd):
        g = self.gui
        _, _, width, height = g.GetClientRect(hwnd)
        x, y = g.ClientToScreen(hwnd, (0, 0))
        return x, y, width, height

    def point(self, hwnd, point):
        g = self.gui
        from win32api import GetCursorPos, GetSystemMetrics
        from pywintypes import error
        try:
            hit = g.WindowFromPoint(point)
            if not hit or g.GetAncestor(hit, 2) != hwnd:
                raise Rejected("pointer_hit_test_failed")
            left, top, width, height = (GetSystemMetrics(i) for i in (76, 77, 78, 79))
            x, y = point[0] - left, point[1] - top
            if not (0 <= x < width <= 65536 and 0 <= y < height <= 65536):
                raise Rejected("pointer_outside_desktop")
            move = Input(0, Event(mouse=Mouse((x * 65536 + width - 1) // width,
                                               (y * 65536 + height - 1) // height,
                                               0, 0xc001, 0, INPUT_MARKER)))
            if self.emit([move]) != 1:
                raise Rejected("pointer_input_rejected")
            hit = g.WindowFromPoint(point)
            if hit and GetCursorPos() == point and g.GetAncestor(hit, 2) == hwnd:
                return
        except error:
            pass
        raise Rejected("pointer_hit_test_failed")

    def foreground(self, hwnd):
        return self.gui.GetForegroundWindow() == hwnd

    def thread_info(self):
        class ThreadInfo(c.Structure):
            _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("active", w.HWND),
                        ("focus", w.HWND), ("capture", w.HWND), ("menu", w.HWND),
                        ("movesize", w.HWND), ("caret", w.HWND), ("rect", w.RECT)]

        info = ThreadInfo()
        info.size = c.sizeof(info)
        query = native(c.WinDLL("user32"), "GetGUIThreadInfo", w.BOOL,
                       w.DWORD, c.POINTER(ThreadInfo))
        if not query(0, c.byref(info)):
            raise Rejected("window_focus_unavailable")
        return info

    def focused(self, hwnd):
        info = self.thread_info()
        return (not info.flags & 0x1e and info.active == hwnd and bool(info.focus)
                and self.gui.GetAncestor(info.focus, 2) == hwnd)

    def keyboard_target(self, hwnd):
        info = self.thread_info()
        if (info.flags & 0x1e or info.active != hwnd or not info.focus
                or self.gui.GetAncestor(info.focus, 2) != hwnd):
            raise Rejected("window_focus_changed")
        user = c.WinDLL("user32")
        thread_id = native(user, "GetWindowThreadProcessId", w.DWORD, w.HWND,
                           c.POINTER(w.DWORD))(info.focus, None)
        layout = native(user, "GetKeyboardLayout", w.HANDLE, w.DWORD)(thread_id) if thread_id else None
        if not layout:
            raise Rejected("keyboard_layout_unavailable")
        caps_lock = bool(native(user, "GetKeyState", w.SHORT, c.c_int)(0x14) & 1)
        return info.focus, layout, caps_lock

    def pointer_ready(self, hwnd):
        info = self.thread_info()
        return (info.active == hwnd and not info.flags & 0x1e
                and (not info.capture or self.gui.GetAncestor(info.capture, 2) == hwnd))

    @staticmethod
    def require_released_inputs():
        query = native(c.WinDLL("user32"), "GetAsyncKeyState", c.c_short, c.c_int)
        if any(query(vk) & 0x8000 for vk in (1, 2, 4, 16, 17, 18, 91, 92)):
            raise Rejected("desktop_input_already_held")

    def focus(self, hwnd):
        from pywintypes import error
        if self.foreground(hwnd):
            return True
        try:
            self.gui.SetForegroundWindow(hwnd)
        except error:
            pass
        return self.foreground(hwnd)

    def restore_minimized(self, hwnd):
        if self.gui.IsIconic(hwnd):
            restore = native(c.WinDLL("user32"), "ShowWindowAsync", w.BOOL, w.HWND, c.c_int)
            restore(hwnd, 9)

    def activation_point(self, hwnd):
        """Find an exposed title bar point. Client controls are never eligible."""
        left, top, right, bottom = self.gui.GetWindowRect(hwnd)
        user = c.WinDLL("user32", use_last_error=True)
        get_dpi = native(user, "GetDpiForWindow", w.UINT, w.HWND)
        scale = max(96, get_dpi(hwnd))
        for y_offset in (14, 24, 34, 44):
            y = top + y_offset * scale // 96
            if y >= bottom:
                break
            for fraction in (2, 1, 3):
                point = left + (right - left) * fraction // 4, y
                if self.title_bar_at(hwnd, point):
                    return point
        return None

    def title_bar_at(self, hwnd, point):
        if self.gui.WindowFromPoint(point) != hwnd or not all(-32768 <= v <= 32767 for v in point):
            return False
        info = self.thread_info()
        if info.capture or info.flags & 0x1e:
            return False
        x, y = point
        packed_point = ((y & 0xffff) << 16) | (x & 0xffff)
        result = c.c_size_t()
        query = native(c.WinDLL("user32", use_last_error=True), "SendMessageTimeoutW", w.LPARAM,
                       w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, c.POINTER(c.c_size_t))
        # WM_NCHITTEST, SMTO_ABORTIFHUNG | SMTO_ERRORONEXIT, HTCAPTION.
        return (bool(query(hwnd, 0x84, 0, packed_point, 0x22, 50, c.byref(result)))
                and result.value == 2)

    def capture(self, hwnd):
        # PrintWindow can block inside an unresponsive app. Bound it in a child
        # so a stop request can finish even if the application hangs.
        self.interactive()
        _, pid = self.process.GetWindowThreadProcessId(hwnd)
        command = [sys.executable, '-E', '-s', '-B', str(Path(__file__).with_name('capture_worker.py')), str(hwnd), str(pid)]
        try:
            result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW, timeout=5, check=True)
            header, data = result.stdout.split(b"\n", 1)
            width, height = map(int, header.split())
            if (not 0 < len(data) <= 2 * 1024 * 1024 or not data.startswith(b"\x89PNG\r\n\x1a\n")
                    or not 0 < width <= 2560 or not 0 < height <= 1440):
                raise ValueError("unexpected screenshot")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise Rejected("window_capture_unavailable") from exc
        return data, width, height

    def _accessibility(self, hwnd, pid, *, with_points=False, read=False):
        self.interactive()
        source = Path(__file__).with_name("window_accessibility.cs")
        env = {**os.environ, "WINDOWS_OPERATOR_UIA_SOURCE": os.fspath(source),
               "WINDOWS_OPERATOR_UIA_HWND": str(hwnd), "WINDOWS_OPERATOR_UIA_PID": str(pid),
               "WINDOWS_OPERATOR_UIA_POINTS": str(int(with_points)),
               "WINDOWS_OPERATOR_UIA_READ": str(int(read))}
        try:
            completed = subprocess.run([str(self.system / "WindowsPowerShell/v1.0/powershell.exe"),
                                        "-NoProfile", "-NonInteractive", "-MTA", "-Command", UIA_INSPECT],
                                       env=env, encoding="utf-8", capture_output=True, check=True,
                                       stdin=subprocess.DEVNULL, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
            if len(completed.stdout) > 65536:
                raise ValueError("Accessibility output too large")
            return json.loads(completed.stdout)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            reason = "focused_text_unavailable" if read else "accessibility_controls_unavailable"
            raise Rejected(reason) from exc

    def inspect(self, hwnd, *, with_points=False):
        _, pid = self.process.GetWindowThreadProcessId(hwnd)
        controls = self._accessibility(hwnd, pid, with_points=with_points)
        if not isinstance(controls, list) or len(controls) > 60 or any(not isinstance(item, dict) for item in controls):
            raise Rejected("accessibility_controls_unavailable")
        return controls

    def read_focused_text(self, hwnd, pid):
        focus = self.thread_info().focus
        if not focus or self.gui.GetAncestor(focus, 2) != hwnd:
            raise Rejected("window_focus_changed")
        result = self._accessibility(hwnd, pid, read=True)
        if (not isinstance(result, dict) or set(result) != {"control_id", "value", "truncated"}
                or not isinstance(result["control_id"], str)
                or not re.fullmatch(r"uia:-?[0-9]+(?:,-?[0-9]+){0,31}", result["control_id"])
                or len(result["control_id"]) > 128
                or not isinstance(result["value"], str) or len(result["value"]) > 512
                or type(result["truncated"]) is not bool):
            raise Rejected("focused_text_unavailable")
        if self.thread_info().focus != focus:
            raise Rejected("window_focus_changed")
        return result
