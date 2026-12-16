"""Content-free physical takeover observer from the Windows controller."""

import ctypes as c
from ctypes import wintypes as w
from threading import Event as Signal, Thread
import time

from win_primitives import INPUT_MARKER, NativeRejected as Rejected, native
from window_core import MouseOverride, takeover_input_kind


class Activity:
    """Observe without blocking input or recording input history."""
    def __init__(self, *, deliberate_mouse_override=False):
        self.ready, self.pong = Signal(), Signal()
        self.thread_id, self.available, self.changed = 0, False, False
        self.physical_left_down = False
        self.interruption = None
        self.mouse_override = MouseOverride() if deliberate_mouse_override else None
        self.thread = Thread(target=self._watch, daemon=True)
        self.thread.start()

    def checkpoint(self):
        if not self.ready.wait(1) or not self.available:
            raise Rejected("desktop_activity_unavailable")
        self.pong.clear()
        post = native(c.WinDLL("user32"), "PostThreadMessageW", w.BOOL,
                      w.DWORD, w.UINT, w.WPARAM, w.LPARAM)
        if not post(self.thread_id, 0x8001, 0, 0) or not self.pong.wait(0.2):
            raise Rejected("desktop_activity_unavailable")
        if self.changed:
            raise Rejected("user_active")

    def close(self):
        if self.thread_id:
            native(c.WinDLL("user32"), "PostThreadMessageW", w.BOOL,
                   w.DWORD, w.UINT, w.WPARAM, w.LPARAM)(self.thread_id, 0x12, 0, 0)

    def _watch(self):
        class LowMouse(c.Structure):
            _fields_ = [("point", w.POINT), ("data", w.DWORD), ("flags", w.DWORD),
                        ("time", w.DWORD), ("extra", c.c_size_t)]

        class LowKey(c.Structure):
            _fields_ = [("vk", w.DWORD), ("scan", w.DWORD), ("flags", w.DWORD),
                        ("time", w.DWORD), ("extra", c.c_size_t)]

        user, kernel = c.WinDLL("user32"), c.WinDLL("kernel32")
        result_type = c.c_ssize_t
        callback_type = c.WINFUNCTYPE(result_type, c.c_int, w.WPARAM, w.LPARAM)
        forward = native(user, "CallNextHookEx", result_type, w.HANDLE, c.c_int, w.WPARAM, w.LPARAM)
        install = native(user, "SetWindowsHookExW", w.HANDLE, c.c_int, callback_type, w.HMODULE, w.DWORD)
        remove = native(user, "UnhookWindowsHookEx", w.BOOL, w.HANDLE)
        module = native(kernel, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)(None)

        def listener(structure, *, mouse_hook=False):
            @callback_type
            def callback(code, message, pointer):
                if code == 0:
                    event = structure.from_address(pointer)
                    own_input = event.extra == INPUT_MARKER
                    physical = mouse_hook and not event.flags & 1
                    if self.mouse_override:
                        kind = takeover_input_kind(mouse_hook=mouse_hook, message=message,
                                                   flags=event.flags, own_input=own_input)
                        if mouse_hook and message == 0x200:
                            point = event.point.x, event.point.y
                            if self.mouse_override.observe(point, time.monotonic(), physical=kind == "mouse_motion"):
                                kind = "sustained_mouse_motion"
                        if physical and not own_input and message in (0x201, 0x202):
                            self.physical_left_down = message == 0x201
                        if kind and kind != "mouse_motion" and self.interruption is None:
                            self.interruption = kind
                            self.changed = True
                    elif not own_input:
                        self.changed = True
                return forward(None, code, message, pointer)
            return callback

        keyboard, pointer = listener(LowKey), listener(LowMouse, mouse_hook=True)
        message = w.MSG()
        native(user, "PeekMessageW", w.BOOL, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT,
               w.UINT)(c.byref(message), None, 0, 0, 0)
        self.thread_id = kernel.GetCurrentThreadId()
        hooks = [install(13, keyboard, module, 0), install(14, pointer, module, 0)]
        try:
            self.available = all(hooks)
            self.ready.set()
            if self.available:
                next_message = native(user, "GetMessageW", w.BOOL, c.POINTER(w.MSG),
                                      w.HWND, w.UINT, w.UINT)
                while next_message(c.byref(message), None, 0, 0) > 0:
                    if message.message == 0x8001:
                        self.pong.set()
        finally:
            self.available = False
            for hook in hooks:
                if hook:
                    remove(hook)
