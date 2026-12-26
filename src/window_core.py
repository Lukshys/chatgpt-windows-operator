"""Reviewed application-window controller subset preserved for fixture-only checks.

Attribution: extracted from the Windows Operator developed by Lukshys.
The native adapter and local approval boundary are separate modules.
"""

from base64 import b64encode
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import hmac
import os
from io import BytesIO
import re
import secrets
import time

from win_primitives import INPUT_MARKER, NativeRejected as Rejected, image_identity, native, parent_process_id


OPERATIONS = frozenset({
    "discover", "launch", "windows", "bind", "focus", "switch", "capture", "inspect",
    "move", "click", "right_click", "double_click", "drag", "scroll", "type", "keys",
    "type_keyboard", "read_focused_text", "dialogs",
})
REQUEST_OPERATIONS = OPERATIONS - {"dialogs"} | {"bind_capture", "launch_capture", "click_control"}
POINTER = {"move", "click", "right_click", "double_click", "drag", "scroll"}
WINDOW_ID = r"[0-9]{1,12}:[0-9]{1,12}"
CONTROL_ID = r"uia:-?[0-9]+(?:,-?[0-9]+)*"
REGION_FIELDS = {"x", "y", "width", "height"}
FRAME_TTL_SECONDS = 45
LAUNCH_WINDOW_WAIT_SECONDS = 2
PACKAGED_HANDOFF_SECONDS = 12
KEYS = {"ENTER": 13, "ESC": 27, "TAB": 9, "BACKSPACE": 8, "DELETE": 46,
        "LEFT": 37, "UP": 38, "RIGHT": 39, "DOWN": 40, "HOME": 36, "END": 35,
        "PAGEUP": 33, "PAGEDOWN": 34, "SPACE": 32}
SHORTCUTS = {"CTRL+" + letter: (17, ord(letter)) for letter in "ACFJLNOSVXYZ"}
SHORTCUTS.update({"SHIFT+TAB": (16, 9), "CTRL+SHIFT+TAB": (17, 16, 9),
                  "CTRL+TAB": (17, 9), "CTRL+SHIFT+Z": (17, 16, 90),
                  "CTRL+HOME": (17, 36), "CTRL+END": (17, 35)})




def crop_capture(data, width, height, region):
    from PIL import Image

    x, y, crop_width, crop_height = (region[key] for key in ("x", "y", "width", "height"))
    if x + crop_width > width or y + crop_height > height:
        raise Rejected("capture_region_outside_frame")
    try:
        with Image.open(BytesIO(data), formats=("PNG",)) as image, BytesIO() as output:
            if image.size != (width, height):
                raise ValueError("Unexpected screenshot dimensions")
            with image.crop((x, y, x + crop_width, y + crop_height)) as cropped:
                cropped.save(output, format="PNG")
            if output.tell() > 2 * 1024 * 1024:
                raise ValueError("Focused screenshot exceeds payload limit")
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise Rejected("window_capture_unavailable") from exc


def valid_request(args):
    if (not isinstance(args, dict) or not isinstance(args.get("operation"), str)
            or args["operation"] not in REQUEST_OPERATIONS):
        return False
    op = args["operation"]
    if op in {"discover", "windows", "capture_desktop"}:
        return set(args) == {"operation"}
    if op in {"launch", "launch_capture"}:
        fields = {"operation", "app_id"}
        if op == "launch_capture" and "region" in args:
            if not valid_region(args["region"]):
                return False
            fields.add("region")
        return (set(args) == fields and isinstance(args["app_id"], str)
                and bool(re.fullmatch(r"[0-9a-f]{32}", args["app_id"])))
    if op in {"bind", "bind_capture", "focus", "switch", "capture", "inspect", "read_focused_text"}:
        fields = {"operation", "window_id"}
        if op in {"capture", "bind_capture"} and "region" in args:
            if not valid_region(args["region"]):
                return False
            fields.add("region")
        return (set(args) == fields and isinstance(args["window_id"], str)
                and bool(re.fullmatch(WINDOW_ID, args["window_id"])))
    if op in {"type", "type_keyboard"}:
        value = args.get("text")
        return (set(args) == {"operation", "text"} and isinstance(value, str)
                and 0 < len(value) <= 512 and all(ch.isprintable() for ch in value)
                and (op == "type" or value.isascii()))
    if op == "keys":
        value = args.get("keys")
        return set(args) == {"operation", "keys"} and isinstance(value, str) and (
            value in KEYS or value in SHORTCUTS)
    if op == "click_control":
        return (set(args) == {"operation", "frame", "window_id", "control_id"}
                and isinstance(args["frame"], str) and bool(re.fullmatch(r"[0-9a-f]{32}", args["frame"]))
                and isinstance(args["window_id"], str) and bool(re.fullmatch(WINDOW_ID, args["window_id"]))
                and isinstance(args["control_id"], str) and len(args["control_id"]) <= 128
                and bool(re.fullmatch(CONTROL_ID, args["control_id"])))
    fields = {"operation", "frame", "x", "y"}
    if "coordinate_space" in args:
        if args["coordinate_space"] != "full_window_png":
            return False
        fields.add("coordinate_space")
    numbers = ["x", "y"]
    if op == "drag":
        fields.update(("end_x", "end_y"))
        numbers.extend(("end_x", "end_y"))
    if op == "scroll":
        fields.add("amount")
        amount = args.get("amount")
        if type(amount) is not int or not 1 <= abs(amount) <= 6:
            return False
    return (set(args) == fields and isinstance(args["frame"], str)
            and bool(re.fullmatch(r"[0-9a-f]{32}", args["frame"]))
            and all(type(args[key]) is int and 0 <= args[key] < 8192 for key in numbers))


def valid_region(region):
    return (isinstance(region, dict) and set(region) == REGION_FIELDS
            and all(type(value) is int for value in region.values())
            and 0 <= region["x"] < 2560 and 0 <= region["y"] < 1440
            and 0 < region["width"] <= 2560 and 0 < region["height"] <= 1440)


def intersection(first, second):
    left, top = max(first[0], second[0]), max(first[1], second[1])
    right, bottom = min(first[2], second[2]), min(first[3], second[3])
    return (left, top, right, bottom) if left < right and top < bottom else None


def projected_box(bounds, rectangle, width, height):
    left, top, right, bottom = bounds
    return ((rectangle[0] - left) * width // (right - left),
            (rectangle[1] - top) * height // (bottom - top),
            (rectangle[2] - left) * width // (right - left),
            (rectangle[3] - top) * height // (bottom - top))


class Mouse(c.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD),
                ("flags", w.DWORD), ("time", w.DWORD), ("extra", c.c_size_t)]


class Keyboard(c.Structure):
    _fields_ = [("key", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class Event(c.Union):
    _fields_ = [("mouse", Mouse), ("keyboard", Keyboard)]


class Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("event", Event)]


def mouse(flag, amount=0):
    return Input(0, Event(mouse=Mouse(0, 0, amount & 0xffffffff, flag, 0, INPUT_MARKER)))


def key(vk, scan=0, flags=0):
    return Input(1, Event(keyboard=Keyboard(vk, scan, flags, 0, INPUT_MARKER)))


def keyboard_text_plan(text, layout, caps_lock):
    """Preflight every character before sending ordinary keyboard events."""
    if any(not 32 <= ord(char) <= 126 for char in text):
        raise Rejected("keyboard_text_character_unavailable")
    user = c.WinDLL("user32")
    find_key = native(user, "VkKeyScanExW", w.SHORT, w.WCHAR, w.HANDLE)
    find_scan = native(user, "MapVirtualKeyExW", w.UINT, w.UINT, w.UINT, w.HANDLE)
    translate = native(user, "ToUnicodeEx", c.c_int, w.UINT, w.UINT,
                       c.POINTER(w.BYTE), w.LPWSTR, c.c_int, w.UINT, w.HANDLE)
    plan = []
    for char in text:
        mapped = find_key(char, layout)
        vk, modifiers = mapped & 0xff, (mapped & 0xffff) >> 8
        if not (vk == 0x20 or 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5a
                or 0xba <= vk <= 0xc0 or 0xdb <= vk <= 0xde or vk == 0xe2) or modifiers & ~1:
            raise Rejected("keyboard_text_character_unavailable")
        scan = find_scan(vk, 0, layout)
        shifted = bool(modifiers & 1) ^ (caps_lock and char.isalpha())
        state = (w.BYTE * 256)()
        state[0x10], state[0x14] = (0x80 if shifted else 0), int(caps_lock)
        out = c.create_unicode_buffer(8)
        # Flag 4 asks Windows to translate without changing its dead-key state.
        if not 0 < scan <= 0xff or translate(vk, scan, state, out, len(out), 4, layout) != 1 or out.value != char:
            raise Rejected("keyboard_text_character_unavailable")
        pairs = [(key(0, 0x2a, 8), key(0, 0x2a, 10))] if shifted else []
        pairs.append((key(0, scan, 8), key(0, scan, 10)))
        plan.append(pairs)
    return plan


class MouseOverride:
    """Distinguish sustained physical mouse movement from a bump or jitter."""
    HOLD_SECONDS = 2.0
    MAX_GAP_SECONDS = 0.5
    STEP_PIXELS = 4
    MIN_TRAVEL_PIXELS = 64

    def __init__(self):
        self.anchor = self.started = self.last = None
        self.travel = 0

    def observe(self, point, now, *, physical):
        previous = self.anchor
        if not physical or previous is None:
            self.anchor = point
            return False
        distance = abs(point[0] - previous[0]) + abs(point[1] - previous[1])
        if distance < self.STEP_PIXELS:
            return False
        self.anchor = point
        if self.last is None or now - self.last > self.MAX_GAP_SECONDS:
            self.started = now
            self.travel = 0
        self.last = now
        self.travel += distance
        return now - self.started >= self.HOLD_SECONDS and self.travel >= self.MIN_TRAVEL_PIXELS


def takeover_input_kind(*, mouse_hook, message, flags, own_input):
    """Return only a coarse kind of physical intervention."""
    injected = flags & (0x01 if mouse_hook else 0x10)
    if own_input or injected:
        return None
    if not mouse_hook:
        return "physical_key" if message in (0x100, 0x104) else None
    if message == 0x200:
        return "mouse_motion"
    if message in (0x201, 0x204, 0x207, 0x20B):
        return "physical_mouse_button"
    if message in (0x20A, 0x20E):
        return "physical_wheel"
    return None


class WindowTask:
    def __init__(self, backend, grants, *, dpi, emit):
        self.windows, self.grants = backend, grants
        self.ownership = None
        self.dpi, self.emit = dpi, emit
        self.activity = None
        self.clear()

    def clear(self):
        if self.activity is not None:
            self.activity.close()
            self.activity = None
        self.claim = None
        self.saved_app = None
        self.takeover = False
        self.listed = {}
        self.bound = {}
        self.active = self.frame = None
        self.control_frame = None
        self.launch_requested = set()
        self.pending_packaged_launches = {}

    def begin(self, lease_id, grant_id, mode, *, saved_app=None, takeover=False):
        self.grants.consume(grant_id, mode)
        ticket = secrets.token_urlsafe(32)
        self.claim = (lease_id, grant_id, mode, sha256(ticket.encode()).digest())
        self.saved_app = saved_app
        self.takeover = takeover
        return ticket

    def authorized(self, lease_id, ticket):
        return (self.claim and lease_id == self.claim[0] and isinstance(ticket, str)
                and re.fullmatch(r"[A-Za-z0-9_-]{43}", ticket)
                and hmac.compare_digest(sha256(ticket.encode()).digest(), self.claim[3]))

    @staticmethod
    def control_click_points(controls, frame):
        token, _, (left, top, client_width, client_height), width, height, _, region = frame
        result = []
        for control in controls:
            hint = {key: value for key, value in control.items() if key != "screen_point"}
            point = control.get("screen_point")
            if isinstance(point, dict) and type(point.get("x")) is int and type(point.get("y")) is int:
                dx, dy = point["x"] - left, point["y"] - top
                if 0 <= dx < client_width and 0 <= dy < client_height:
                    x = (dx * width + client_width - 1) // client_width
                    y = (dy * height + client_height - 1) // client_height
                    in_crop = region is None or (
                        region["x"] <= x < region["x"] + region["width"]
                        and region["y"] <= y < region["y"] + region["height"])
                    if (in_crop and x < width and y < height and x * client_width // width == dx
                            and y * client_height // height == dy):
                        hint["click"] = {"frame": token, "x": x, "y": y,
                                         "coordinate_space": "full_window_png"}
            result.append(hint)
        return result

    @staticmethod
    def match_control_click(controls, control_id, frame):
        matches = [item for item in controls if item.get("control_id") == control_id]
        if len(matches) != 1:
            raise Rejected("uia_click_target_unavailable")
        control = matches[0]
        click = control.get("click")
        if (not control.get("enabled") or control.get("offscreen") or not click or click["frame"] != frame):
            raise Rejected("uia_click_target_unavailable")
        signature = (control.get("name"), control.get("control_type"), control.get("automation_id"),
                     click["x"], click["y"], click["coordinate_space"])
        return click, signature

    def launch_status(self, windows, apps, guard, *, launched, can_bind, defer_focus=False):
        result = {"launched": launched, "foreground": False,
                  "state": "window_selection_required" if len(windows) > 1 else "foreground_unavailable",
                  "windows": [{"window_id": wid} for wid in windows]}
        if len(windows) != 1:
            return result
        if not can_bind:
            return dict(result, state="window_found")
        wid, target = next(iter(windows.items()))
        if defer_focus:
            return dict(result, state="window_found", window_id=wid)
        if self.focus_target(target, apps, guard):
            result.update(state="ready_to_bind", foreground=True, window_id=wid)
        elif self.windows.gui.IsIconic(target[0]):
            result["state"] = "window_minimized"
        return result

    def visible_foreground(self, hwnd):
        return self.windows.foreground(hwnd) and not self.windows.gui.IsIconic(hwnd)

    def wait_for_foreground(self, target, apps, guard, *, timeout=0.4):
        hwnd = target[0]
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            guard()
            if self.windows.identity(hwnd, apps) != target:
                return False
            if self.visible_foreground(hwnd):
                return True
            time.sleep(0.025)
        return False

    def pointer(self, op, args, hwnd, frame, verify):
        _, _, bounds, width, height, _, region = frame
        if region is not None and args.get("coordinate_space") != "full_window_png":
            raise Rejected("focused_frame_requires_full_window_coordinates")
        x0, y0, client_width, client_height = bounds

        def map_point(x, y):
            if x >= width or y >= height:
                raise Rejected("pointer_outside_frame")
            if region is not None and not (
                    region["x"] <= x < region["x"] + region["width"]
                    and region["y"] <= y < region["y"] + region["height"]):
                raise Rejected("pointer_outside_capture_region")
            return x0 + x * client_width // width, y0 + y * client_height // height

        def go(point):
            verify()
            if not self.windows.pointer_ready(hwnd):
                raise Rejected("pointer_capture_outside_window")
            if self.windows.bounds(hwnd) != bounds:
                raise Rejected("window_geometry_changed")
            self.windows.point(hwnd, point)
            verify()
            if not self.windows.pointer_ready(hwnd):
                raise Rejected("pointer_capture_outside_window")
            if self.windows.bounds(hwnd) != bounds:
                raise Rejected("window_geometry_changed")

        def inject(*events):
            count = self.emit(events)
            if count != len(events):
                if count and events and events[0].event.mouse.flags in {2, 8}:
                    self.emit([mouse(4 if events[0].event.mouse.flags == 2 else 16)])
                raise Rejected("pointer_input_rejected")

        start = map_point(args["x"], args["y"])
        if op == "drag":
            end = map_point(args["end_x"], args["end_y"])
            steps = max(1, (max(abs(b - a) for a, b in zip(start, end)) + 11) // 12)
            if steps > 256:
                raise Rejected("pointer_drag_too_long")
            go(start)
            inject(mouse(2))
            try:
                for step in range(1, steps + 1):
                    go(tuple(a + (b - a) * step // steps for a, b in zip(start, end)))
                    time.sleep(0.01)
            finally:
                if not (self.takeover and self.activity and self.activity.physical_left_down):
                    inject(mouse(4))
            return
        go(start)
        if op == "move":
            return
        if op == "scroll":
            inject(mouse(0x800, args["amount"] * 120))
        elif op == "right_click":
            inject(mouse(8), mouse(16))
        else:
            inject(mouse(2), mouse(4))
            if op == "double_click":
                time.sleep(0.04)
                go(start)
                inject(mouse(2), mouse(4))

    def execute(self, args, checkpoint):
        if not self.claim or not valid_request(args):
            raise Rejected("window_task_request_invalid")
        _, grant_id, mode, _ = self.claim
        op = args["operation"]
        if self.saved_app is not None:
            grant = self.grants.get(grant_id, mode)
            alias, aumid, identity = self.saved_app
            aliases = grant.get("app_aliases")
            if (not isinstance(aliases, dict) or aliases.get(alias) != aumid
                    or grant["apps"].get(aumid) != identity):
                raise Rejected("saved_app_permission_changed")
            apps = {aumid: identity}
        else:
            grant = self.grants.get(grant_id, mode)
            apps = grant["apps"]
        required_operations = {"bind", "capture"} if op == "bind_capture" else {op}
        if op == "launch_capture":
            required_operations = {"launch", "windows", "bind", "capture"}
        if op == "click_control":
            required_operations = {"inspect", "click"}
        if not required_operations.issubset(grant["operations"]):
            raise Rejected("owner_grant_action_denied")
        if self.takeover and grant.get("allow_takeover") is not True:
            raise Rejected("owner_takeover_permission_required")
        with self.dpi():
            def guard():
                checkpoint()
                try:
                    self.windows.interactive()
                except PermissionError as exc:
                    raise Rejected("interactive_desktop_unavailable") from exc
                if time.time() >= grant["expires"]:
                    raise Rejected("owner_grant_expired")
                if mode != "together" or self.takeover:
                    if self.activity is None:
                        raise Rejected("desktop_activity_unavailable")
                    self.activity.checkpoint()

            guard()
            operations = grant["operations"]
            result = self._execute(op, args, apps, guard, can_list="windows" in operations,
                                   can_bind={"windows", "bind"} <= set(operations))
            if self.takeover:
                guard()
            return dict(result, action=op)

    def _execute(self, op, args, apps, guard, *, can_list=False, can_bind=False,
                 defer_launch_focus=False, wait_for_activation=False):
        if op == "launch_capture":
            launch = self._execute("launch", {"app_id": args["app_id"]}, apps, guard,
                                   can_list=can_list, can_bind=can_bind, defer_launch_focus=True)
            window_id = launch.get("window_id")
            if window_id is None:
                return dict(launch, capture_state="not_attempted")
            capture_args = {"window_id": window_id}
            if "region" in args:
                capture_args["region"] = args["region"]
            try:
                result = self._execute("bind_capture", capture_args, apps, guard,
                                       wait_for_activation=launch["launched"])
            except Rejected as error:
                if str(error) not in {"window_identity_changed", "window_identity_changed_or_unlisted"}:
                    raise
                return dict(launch, capture_state="unavailable", capture_error=str(error))
            return {**launch, **result, "foreground": result["focused"],
                    "state": "captured" if result["capture_state"] == "captured" else "bound"}
        if op in {"discover", "launch"}:
            catalog = self.windows.catalog()
            guard()
            if op == "discover":
                results = [{"app_id": app_id, "name": row["Name"], "authorized": True}
                           for app_id, row in catalog.items()
                           if row["AppID"] in apps]
                return {"apps": results, "result_count": len(results)}
            row = catalog.get(args["app_id"])
            if not row or row["AppID"] not in apps:
                raise Rejected("owner_grant_app_denied")
            self.frame = None
            aumid = row["AppID"]
            approved_app = {aumid: apps[aumid]}
            existing = self.windows.windows(approved_app)
            guard()
            if existing:
                if not can_list:
                    return {"launched": False, "state": "window_exists"}
                self.listed.update(existing)
                return self.launch_status(existing, apps, guard, launched=False, can_bind=can_bind,
                                          defer_focus=defer_launch_focus)
            if aumid in self.launch_requested:
                return {"launched": False, "ready": False, "state": "window_not_available_after_launch",
                        "windows": []}
            self.launch_requested.add(aumid)
            intent = self.ownership.begin("app", checkpoint=guard) if self.ownership else None
            packaged = intent is not None and "family" in apps[aumid]
            process = None
            if packaged:
                until = time.monotonic() + PACKAGED_HANDOFF_SECONDS
                observer = self.ownership.windows
                before = observer.activation_clock()
                pid = self.windows.launch_packaged(aumid, apps[aumid])
                after = observer.activation_clock()
                identity = observer.packaged_process(pid)
                if (identity is not None and identity[0] == pid and before <= identity[1] <= after
                        and identity[2] == observer.desktop()[0] and identity[3] == aumid.casefold()):
                    process = identity
                    self.pending_packaged_launches[aumid] = (intent, process, until)
                else:
                    return {"launched": True, "ready": False, "state": "launch_ownership_pending", "windows": []}
            else:
                launcher = self.windows.launch(aumid, apps[aumid])
                if intent:
                    try:
                        process = self.ownership.windows.process_identity(launcher.pid)
                    except OSError:
                        pass
            deadline = time.monotonic() + LAUNCH_WINDOW_WAIT_SECONDS
            while True:
                guard()
                found = self.windows.windows(approved_app)
                guard()
                if found:
                    if packaged:
                        if not self._bind_packaged_launch(intent, process, found, approved_app, guard):
                            return {"launched": True, "ready": False, "state": "launch_ownership_pending", "windows": []}
                        self.pending_packaged_launches.pop(aumid, None)
                    elif process is not None:
                        self.ownership.bind_process_windows(intent, process, [row[0] for row in found.values()])
                    if not can_list:
                        return {"launched": True, "state": "window_found"}
                    self.listed.update(found)
                    return self.launch_status(found, apps, guard, launched=True, can_bind=can_bind,
                                              defer_focus=defer_launch_focus)
                if time.monotonic() >= deadline:
                    return {"launched": True, "ready": False, "state": "starting", "windows": []}
                time.sleep(0.1)
        if op == "windows":
            for aumid, (intent, activation, until) in tuple(self.pending_packaged_launches.items()):
                if time.monotonic() >= until or aumid not in apps:
                    self.pending_packaged_launches.pop(aumid, None)
                    continue
                approved_app = {aumid: apps[aumid]}
                if self._bind_packaged_launch(intent, activation, self.windows.windows(approved_app), approved_app, guard):
                    self.pending_packaged_launches.pop(aumid, None)
            self.listed = self.windows.windows(apps)
            guard()
            result = []
            for wid, identity in self.listed.items():
                item = {"window_id": wid, "name": self.windows.window_label(identity)}
                if len(identity) == 6:
                    owner = identity[5]
                    owner_id = f"{owner[0]}:{owner[1]}"
                    if self.listed.get(owner_id) != owner:
                        continue
                    item["owner_window_id"] = owner_id
                result.append(item)
            return {"windows": result}

        if op == "bind_capture":
            window_id = args["window_id"]
            binding = self._execute("bind", {"window_id": window_id}, apps, guard)
            if (wait_for_activation and binding.get("activation") == "waiting_for_foreground"
                    and self.wait_for_foreground(self.bound[window_id], apps, guard)):
                binding["focused"] = True
                binding.pop("activation")
            if not binding["focused"]:
                return dict(binding, capture_state="unavailable", capture_error="window_focus_changed")
            capture_args = {"window_id": window_id}
            if "region" in args:
                capture_args["region"] = args["region"]
            try:
                capture = self._execute("capture", capture_args, apps, guard)
            except Rejected as error:
                if str(error) not in {
                    "window_identity_changed", "window_focus_changed", "window_minimized",
                    "window_capture_size_unsupported", "window_capture_unavailable",
                    "capture_region_outside_frame", "window_geometry_changed",
                }:
                    raise
                return dict(binding, capture_state="unavailable", capture_error=str(error))
            return dict(binding, **capture, capture_state="captured")

        if op in {"bind", "focus", "switch"}:
            wid = args["window_id"]
            if op == "focus" and wid != self.active:
                raise Rejected("active_window_required")
            target = (self.listed if op == "bind" else self.bound).get(wid)
            if not target or self.windows.identity(target[0], apps) != target:
                raise Rejected("window_identity_changed_or_unlisted")
            guard()
            self.frame = None
            self.bound[wid] = target
            self.active = wid
            focused = self.focus_target(target, apps, guard)
            result = {"window_id": wid, "bound": True, "focused": focused}
            if not focused:
                result["activation"] = ("window_minimized" if self.windows.gui.IsIconic(target[0])
                                        else "waiting_for_foreground")
            return result

        target = self.bound.get(self.active)
        if not target:
            raise Rejected("window_binding_required")
        hwnd = target[0]

        def verify(*, focused=False):
            guard()
            if self.windows.identity(hwnd, apps) != target:
                raise Rejected("window_identity_changed")
            guard()
            if self.windows.gui.IsIconic(hwnd):
                raise Rejected("window_minimized")
            if not self.windows.foreground(hwnd) or focused and not self.windows.focused(hwnd):
                raise Rejected("window_focus_changed")

        verify()
        if op in {"capture", "inspect", "click_control", "read_focused_text"}:
            if args["window_id"] != self.active:
                raise Rejected("active_window_required")
        if op == "read_focused_text":
            verify(focused=True)
            result = self.windows.read_focused_text(hwnd, target[1])
            verify(focused=True)
            return {"window_id": self.active, **result}
        if op == "inspect":
            self.control_frame = None
            frame = self.frame
            framed = (frame is not None and frame[1] == target and self.windows.bounds(hwnd) == frame[2]
                      and time.monotonic() - frame[5] <= FRAME_TTL_SECONDS)
            controls = self.windows.inspect(hwnd, with_points=True) if framed else self.windows.inspect(hwnd)
            verify()
            if framed and self.windows.bounds(hwnd) == frame[2] and time.monotonic() - frame[5] <= FRAME_TTL_SECONDS:
                controls = self.control_click_points(controls, frame)
                self.control_frame = (frame[0], controls)
            else:
                controls = [{k: v for k, v in control.items() if k != "screen_point"} for control in controls]
            return {"window_id": self.active, "controls": controls}
        if op == "capture":
            self.frame = None
            bounds = self.windows.bounds(hwnd)
            if not (1 <= bounds[2] <= 8192 and 1 <= bounds[3] <= 8192 and bounds[2] * bounds[3] <= 16_000_000):
                raise Rejected("window_capture_size_unsupported")
            data, width, height = self.windows.capture(hwnd)
            captured_at = time.monotonic()
            region = args.get("region")
            metadata = {}
            if region is not None:
                captured_at_unix = time.time()
                data = crop_capture(data, width, height, region)
                metadata = {"region": region, "window_width": width, "window_height": height,
                            "coordinate_space": "full_window_png",
                            "captured_at_unix": captured_at_unix,
                            "frame_ttl_seconds": FRAME_TTL_SECONDS}
            verify()
            if bounds != self.windows.bounds(hwnd):
                raise Rejected("window_geometry_changed")
            frame = secrets.token_hex(16)
            self.frame = (frame, target, bounds, width, height, captured_at, region)
            return {"frame": frame, "window_id": self.active,
                    "width": region["width"] if region is not None else width,
                    "height": region["height"] if region is not None else height,
                    "png_base64": b64encode(data).decode("ascii"), **metadata}

        frame, self.frame = self.frame, None
        self.windows.require_released_inputs()
        if op in POINTER or op == "click_control":
            if (not frame or frame[0] != args["frame"] or frame[1] != target
                    or time.monotonic() - frame[5] > FRAME_TTL_SECONDS or self.windows.bounds(hwnd) != frame[2]):
                raise Rejected("fresh_window_frame_required")
            if op == "click_control":
                control_id = args["control_id"]
                if self.control_frame is None or self.control_frame[0] != frame[0]:
                    raise Rejected("inspect_controls_for_current_frame_required")
                _, before = self.match_control_click(self.control_frame[1], control_id, frame[0])
                controls = self.control_click_points(self.windows.inspect(hwnd, with_points=True), frame)
                args, after = self.match_control_click(controls, control_id, frame[0])
                if before != after:
                    raise Rejected("uia_click_target_changed")
                verify()
                op = "click"
            self.pointer(op, args, hwnd, frame, verify)
            return {"input_events": 1, "ui_effect_verified": False}

        def press(pairs, *, keyboard_target=None):
            verify(focused=True)
            self.windows.require_released_inputs()
            if keyboard_target is not None and self.windows.keyboard_target(hwnd) != keyboard_target:
                raise Rejected("keyboard_target_changed")
            events = [item for item, _ in pairs] + [item for _, item in reversed(pairs)]
            count = self.emit(events)
            if count != len(events):
                if count:
                    self.emit([item for _, item in reversed(pairs[:min(count, len(pairs))])])
                raise Rejected("keyboard_input_rejected")

        if op == "keys":
            chord = SHORTCUTS.get(args["keys"]) or (KEYS[args["keys"]],)
            extended = {33, 34, 35, 36, 37, 38, 39, 40, 46}
            press([(key(vk, flags=int(vk in extended)), key(vk, flags=2 | int(vk in extended)))
                   for vk in chord])
            return {"input_events": len(chord), "ui_effect_verified": False}
        if op == "type_keyboard":
            verify(focused=True)
            keyboard_target = self.windows.keyboard_target(hwnd)
            _, layout, caps_lock = keyboard_target
            for pairs in keyboard_text_plan(args["text"], layout, caps_lock):
                press(pairs, keyboard_target=keyboard_target)
                time.sleep(0.02)
            return {"characters": len(args["text"]), "text_mode": "keyboard", "ui_effect_verified": False}
        for char in args["text"]:
            raw = char.encode("utf-16-le")
            for i in range(0, len(raw), 2):
                unit = int.from_bytes(raw[i:i + 2], "little")
                press([(key(0, unit, 4), key(0, unit, 6))])
            time.sleep(0.02)
        return {"characters": len(args["text"]), "ui_effect_verified": False}

    def focus_target(self, target, apps, guard):
        guard()
        hwnd = target[0]
        if self.windows.identity(hwnd, apps) != target:
            raise Rejected("window_identity_changed")
        if self.takeover and self.windows.gui.IsIconic(hwnd):
            self.windows.require_released_inputs()
            self.windows.restore_minimized(hwnd)
            # Restoring is asynchronous. Wait for the actual window state, not the API return value.
            if self.wait_for_foreground(target, apps, guard, timeout=1.5):
                return True
            guard()
            if self.windows.identity(hwnd, apps) != target:
                raise Rejected("window_identity_changed")
        if not self.windows.gui.IsIconic(hwnd):
            self.windows.focus(hwnd)
            if not self.visible_foreground(hwnd) and self.takeover:
                self.activate_window(target, apps, guard)
        guard()
        if self.windows.identity(hwnd, apps) != target:
            raise Rejected("window_identity_changed")
        return self.visible_foreground(hwnd)

    def _packaged_window_process(self, activation, window):
        pid, image = window[5:7] if len(window) == 7 else (window[1], window[4])
        if pid == activation[0]:
            return activation
        observer = self.ownership.windows
        child = observer.packaged_process(pid)
        launcher_image = image_identity(activation[0])
        if (child is None or child[0] != pid or child[2:] != activation[2:]
                or not activation[1] < child[1] == image[2]
                or launcher_image is None or launcher_image[2] != activation[1]
                or os.path.normcase(launcher_image[0]) != os.path.normcase(image[0])
                or parent_process_id(pid) != activation[0]
                or observer.packaged_process(activation[0]) != activation):
            return None
        return child

    def _bind_packaged_launch(self, intent, activation, found, apps, guard):
        if len(found) != 1:
            return False
        window = next(iter(found.values()))
        if len(window) not in (5, 7):
            return False
        process = self._packaged_window_process(activation, window)
        if process is None:
            return False
        hwnd, host = window[:2]
        framed = len(window) == 7
        if framed:
            if (window[3] != "ApplicationFrameWindow" or host == process[0]
                    or window[5] != process[0] or window[6][2] != process[1]):
                return False
        elif len(window) != 5 or host != process[0] or window[4][2] != process[1]:
            return False

        def recheck():
            guard()
            return (self.windows.windows(apps) == found and
                    self._packaged_window_process(activation, window) == process and
                    self.ownership.windows.belongs_to_packaged_process(hwnd, process, framed=framed))

        return self.ownership.bind_packaged_window(intent, hwnd, process, framed=framed, recheck=recheck)

    def activate_window(self, target, apps, guard):
        hwnd = target[0]
        point = self.windows.activation_point(hwnd)
        if point is None:
            return False
        guard()
        if self.windows.identity(hwnd, apps) != target or not self.windows.title_bar_at(hwnd, point):
            return False
        self.windows.require_released_inputs()
        self.windows.point(hwnd, point)
        guard()
        from win32api import GetCursorPos
        if (self.windows.identity(hwnd, apps) != target or GetCursorPos() != point
                or not self.windows.title_bar_at(hwnd, point)):
            return False
        self.windows.require_released_inputs()
        guard()
        if GetCursorPos() != point or not self.windows.title_bar_at(hwnd, point):
            return False
        count = self.emit([mouse(2), mouse(4)])
        if count != 2:
            if count:
                self.emit([mouse(4)])
            raise Rejected("pointer_input_rejected")
        return self.wait_for_foreground(target, apps, guard)
