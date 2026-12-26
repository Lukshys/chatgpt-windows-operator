"""Test MCP schema, fail-closed permissions and v9 window guards with inert Windows boundaries."""

import asyncio
import base64
from contextlib import closing, nullcontext
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
import jwt
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from native_backend import Windows
from connect import clear_connection, load_connection, save_connection, tunnel_state
from control_state import ControlState
from local_pairing import LocalPairing
from owner_auth import OwnerTokenVerifier, SCOPE as OWNER_SCOPE
from catalog import app_fingerprint, app_ref, build_catalog, desktop_executable, LEGACY_FAMILIES
from server import Sessions, application_operations
from session import NativePolicy, NativeSession
from settings import DEFAULT, authorised, identity_matches, load, save
from standing_grants import StandingGrants
from window_core import POINTER, Rejected, WindowTask, crop_capture, keyboard_text_plan, valid_request


TICKET = "A" * 43
FRAME = "a" * 32
WINDOW = "10:20"
SECOND = "11:20"
CALCULATOR_FAMILY = LEGACY_FAMILIES["calculator"]
CALCULATOR = CALCULATOR_FAMILY + "!App"
DEMO = "Example.Studio_abcd1234efghi!Editor"
DEMO_REF = app_ref("package", DEMO)
DEMO_ROW = {"Name": "Example Studio", "AppID": DEMO, "family": DEMO.split("!")[0]}
SCOPE = {"vision": True, "pointer": True, "keyboard": True}


class MockNative:
    def __init__(self, selected, row, folder, *, scopes, duration, revoked, standing=False):
        self.active = False
        self.calls = []
        self.revoked = revoked
        self.standing = standing
        self.frame = False
        self.color = (0, 0, 0)

    def acquire(self):
        self.active = True
        return TICKET

    def status(self):
        return {"active": self.active}

    def operate(self, ticket, request):
        if ticket != TICKET or not self.active or self.revoked():
            raise Rejected("native_session_denied")
        if not valid_request(request):
            raise Rejected("window_task_request_invalid")
        op = request["operation"]
        self.calls.append(request)
        if op == "discover":
            return {"apps": [{"app_id": DEMO_REF}]}
        if op == "launch":
            return {"window_id": WINDOW}
        if op == "bind":
            return {"window_id": request["window_id"]}
        if op == "windows":
            return {"windows": [{"window_id": WINDOW}, {"window_id": SECOND}]}
        if op in {"capture", "bind_capture"}:
            self.frame = True
            with Image.new("RGB", (20, 20), self.color) as image, BytesIO() as data:
                image.save(data, format="PNG")
                png = data.getvalue()
            region = request.get("region")
            if region:
                png = crop_capture(png, 20, 20, region)
            return {"frame": FRAME, "window_id": request["window_id"], "region": region,
                    "png_base64": base64.b64encode(png).decode()}
        if op in POINTER:
            if not self.frame or request["frame"] != FRAME:
                raise Rejected("fresh_window_frame_required")
            self.color = (7, 0, 0)
        if op == "type":
            self.color = (7, 8, 0)
        if op == "keys" and request["keys"] == "ENTER":
            self.color = (7, 8, 56)
        self.frame = False
        return {"ui_effect_verified": False}

    def release(self, ticket):
        if ticket != TICKET or not self.active:
            raise Rejected("native_session_denied")
        self.stop()

    def stop(self):
        self.active = False

    request_stop = stop


def configured(path):
    save(path, {**DEFAULT, "apps": {DEMO_REF: {**SCOPE, "identity": app_fingerprint(DEMO_ROW)}}})


def model(path, *, verifier=None):
    settings = path / "settings.json"
    configured(settings)
    return Sessions(settings, path, create=MockNative, verifier=verifier, catalog=lambda: {DEMO_REF: DEMO_ROW,
                    app_ref("package", CALCULATOR): {"Name": "Unapproved app", "AppID": CALCULATOR,
                                                     "family": CALCULATOR_FAMILY}})


def content(result):
    return json.loads(result.content[0].text)


class ControllerTests(unittest.TestCase):
    def test_tunnel_readiness_requires_an_accepted_poll(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / "health.url"
            marker.write_text("http://127.0.0.1:43210", encoding="ascii")
            for status, details, expected in (
                    ("ok", {}, "waiting"),
                    ("degraded", {"http_status": 401}, "rejected"),
                    ("ok", {"last_success": "2026-01-01T00:00:00Z"}, "ready")):
                with self.subTest(expected=expected), patch("connect.LOOPBACK.open") as request:
                    response = request.return_value.__enter__.return_value
                    response.status = 200
                    response.read.return_value = json.dumps(
                        {"schema_version": 1, "status": status, "details": details}).encode()
                    self.assertEqual(tunnel_state(marker), expected)

    def test_policy_only_accepts_exact_package_family(self):
        policy = NativePolicy(DEMO_REF, DEMO_ROW, app_fingerprint(DEMO_ROW))
        self.assertEqual(policy.apps, {DEMO: {"family": DEMO_ROW["family"]}})
        self.assertEqual(list(policy.catalog), [DEMO_REF])

    def test_catalog_accepts_new_packages_and_desktop_targets_without_profiles(self):
        clean = str(Path("fixtures") / "Studio.exe")
        rows = [{"Name": "New desktop app", "Target": clean},
                {"Name": "Argument shortcut", "Target": clean, "Arguments": "--extra"},
                {"Name": "Unknown package", "AppID": "Example.Other_abcd1234efghi!App", "Target": clean},
                {"Name": "New packaged app", "AppID": DEMO}]
        lookup = lambda target: target if target == clean else None
        catalog = build_catalog(rows, [DEMO_ROW["family"]], resolve_desktop=lookup)
        self.assertEqual({row["Name"] for row in catalog.values()}, {"New desktop app", "New packaged app"})
        self.assertIn(app_ref("desktop", clean), catalog)

    def test_shared_explorer_is_excluded_from_general_desktop_grants(self):
        explorer = Path(os.environ["SystemRoot"]) / "explorer.exe"
        self.assertIsNone(desktop_executable(str(explorer)))
        rows = [{"Name": "File Explorer", "AppID": "Microsoft.Windows.Explorer", "Target": str(explorer)}]
        self.assertEqual(build_catalog(rows, []), {})

    def test_desktop_approval_expires_when_binary_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Fixture.exe"
            path.write_bytes(b"first executable fixture")
            row = {"Name": "Unlisted desktop app", "AppID": app_ref("desktop", str(path)), "path": str(path)}
            grant = {**SCOPE, "identity": app_fingerprint(row)}
            self.assertTrue(identity_matches(row, grant))
            path.write_bytes(b"different executable fixture contents")
            self.assertFalse(identity_matches(row, grant))

    def test_desktop_launcher_and_direct_executable_have_independent_grants(self):
        launcher = str(Path("fixture") / "Editor-launcher.exe")
        direct = str(Path("fixture") / "Editor.exe")
        catalog = build_catalog([{"Name": "Example editor", "Target": launcher}], [],
                                resolve_desktop=lambda value: value if value in {launcher, direct} else None)
        self.assertEqual(set(catalog), {app_ref("desktop", launcher), app_ref("desktop", direct)})
        self.assertTrue(catalog[app_ref("desktop", direct)]["Name"].endswith("(direct executable)"))
        self.assertEqual({row["path"] for row in catalog.values()}, {launcher, direct})

    def test_legacy_approval_migrates_only_one_exact_packaged_app(self):
        conf = {"version": 1, "apps": {"calculator": SCOPE}}
        ref = app_ref("package", CALCULATOR)
        catalog = {ref: {"Name": "Localised Calculator", "AppID": CALCULATOR, "family": CALCULATOR_FAMILY},
                   DEMO_REF: DEMO_ROW}
        self.assertEqual(list(authorised(conf, catalog)), [ref])
        catalog["fixture"] = dict(catalog[ref], AppID=CALCULATOR_FAMILY + "!Other")
        self.assertEqual(authorised(conf, catalog), {})

    def test_mouse_rejects_wrong_window_before_input(self):
        backend = Windows.__new__(Windows)
        backend.gui = Mock()
        backend.gui.WindowFromPoint.return_value = 8
        backend.gui.GetAncestor.return_value = 9
        backend.emit = Mock()
        with self.assertRaisesRegex(Rejected, "pointer_hit_test_failed"):
            backend.point(7, (15, 15))
        backend.emit.assert_not_called()

    def test_mixed_monitor_coordinate_projection(self):
        backend = Windows.__new__(Windows)
        backend.gui = Mock()
        backend.gui.WindowFromPoint.return_value = 8
        backend.gui.GetAncestor.return_value = 7
        backend.emit = Mock(return_value=1)
        metrics = {76: -1920, 77: -100, 78: 3840, 79: 1200}
        with patch("win32api.GetSystemMetrics", side_effect=metrics.__getitem__), patch("win32api.GetCursorPos", return_value=(0, 0)):
            backend.point(7, (0, 0))
        mouse = backend.emit.call_args.args[0][0].event.mouse
        self.assertEqual((mouse.dx, mouse.dy), (32768, 5462))

    def test_replaced_window_prevents_focus(self):
        backend = Mock()
        backend.identity.return_value = (2, "changed")
        task = WindowTask(backend, Mock(), dpi=Mock(), emit=Mock())
        with self.assertRaisesRegex(Rejected, "window_identity_changed"):
            task.focus_target((2, "previous"), {}, lambda: None)
        backend.focus.assert_not_called()

    def test_owned_windows_and_standard_dialogs_are_excluded(self):
        backend = Windows.__new__(Windows)
        backend.gui, backend.process = Mock(), Mock()
        backend.gui.GetAncestor.return_value = 6
        backend.policy = NativePolicy(DEMO_REF, DEMO_ROW, app_fingerprint(DEMO_ROW))
        backend.process.GetWindowThreadProcessId.return_value = (12, 34)
        with patch("native_backend.native", return_value=lambda *_: 0), patch("native_backend.image_identity", return_value=("fixture.exe", "fixture", 1)):
            for name, owner in (("#32770", 0), ("ApplicationFrameWindow", 5)):
                backend.gui.GetClassName.return_value = name
                backend.gui.GetWindow.return_value = owner
                self.assertIsNone(backend.identity(6, {CALCULATOR: {"family": CALCULATOR.split("!", 1)[0]}}))

    def test_settings_reject_pointer_without_vision(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            save(path, {**DEFAULT, "apps": {DEMO_REF: {**SCOPE, "vision": False, "identity": app_fingerprint(DEMO_ROW)}}})
            with self.assertRaises(ValueError):
                load(path)

    def test_synthetic_connection_round_trip_uses_isolated_windows_credential(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fixture = {"id": "fixture-tunnel", "key": "synthetic-fixture", "executable": "fixture-client"}
            try:
                save_connection(root, fixture)
                self.assertEqual(load_connection(root), fixture)
            finally:
                clear_connection(root)
            self.assertIsNone(load_connection(root))

    def test_unapproved_app_and_revoked_settings_are_denied(self):
        with tempfile.TemporaryDirectory() as folder:
            gate = model(Path(folder))
            with self.assertRaisesRegex(Rejected, "application_disabled"):
                gate.acquire(app_ref("package", CALCULATOR))
            self.assertEqual([app["name"] for app in gate.discovery()["apps"]], ["Example Studio"])
            ticket = gate.acquire(DEMO_REF)["ticket"]
            save(gate.settings, DEFAULT)
            with self.assertRaisesRegex(Rejected, "native_session_denied"):
                gate.operate(ticket, "windows")

    def test_stop_during_consent_invalidates_later_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            gate = model(Path(folder))
            pending, resume = threading.Event(), threading.Event()
            result = []

            def ask(*args, **kwargs):
                pending.set()
                if not resume.wait(5):
                    raise RuntimeError("Mock consent timeout")
                return MockNative(*args, **kwargs)

            def acquire():
                try:
                    gate.acquire(DEMO_REF)
                except Rejected as error:
                    result.append(str(error))

            gate.create = ask
            worker = threading.Thread(target=acquire)
            worker.start()
            try:
                self.assertTrue(pending.wait(3))
                # Settings and the worker have separate connections to this database.
                control = ControlState(gate.settings.parent)
                control.stop(source="setup")
                self.assertTrue(control.reset(control.read()[0]))
            finally:
                resume.set()
                worker.join(5)
            self.assertEqual(result, ["local_application_permission_revoked"])
            self.assertFalse(gate.status()["active"])

    def test_external_stop_followed_by_reset_never_restores_old_ticket(self):
        with tempfile.TemporaryDirectory() as folder:
            gate = model(Path(folder))
            ticket = gate.acquire(DEMO_REF)["ticket"]
            control = ControlState(gate.settings.parent)
            control.stop(source="setup")
            previous_stop, _ = control.read()
            control.stop(source="mcp")
            self.assertFalse(control.reset(previous_stop))
            self.assertTrue(control.reset(control.read()[0]))
            with self.assertRaisesRegex(Rejected, "native_session_denied"):
                gate.operate(ticket, "windows")
            self.assertEqual(gate.native.calls, [])
            with closing(sqlite3.connect(control.path)) as db:
                self.assertEqual(db.execute("SELECT source, stopped FROM control_events ORDER BY revision").fetchall(),
                                 [("setup", 1), ("mcp", 1), ("setup", 0)])

    def test_failed_emergency_stop_storage_still_revokes_current_worker(self):
        with tempfile.TemporaryDirectory() as folder:
            gate = model(Path(folder))
            ticket = gate.acquire(DEMO_REF)["ticket"]
            with patch.object(gate.control, "stop", side_effect=RuntimeError):
                with self.assertRaisesRegex(Rejected, "emergency_stop_persistence_unavailable"):
                    gate.emergency_stop()
            with self.assertRaisesRegex(Rejected, "emergency_stopped"):
                gate.acquire(DEMO_REF)
            with self.assertRaisesRegex(Rejected, "native_session_denied"):
                gate.operate(ticket, "windows")

    def test_expired_lease_never_reaches_native_guard(self):
        native = NativeSession.__new__(NativeSession)
        native.stopped = threading.Event()
        native.active, native.deadline = True, 0
        native.verify_desktop = Mock()
        with self.assertRaisesRegex(Rejected, "native_session_stopped_or_expired"):
            native.checkpoint()
        native.verify_desktop.assert_not_called()

    def test_restored_pointer_variants_honor_region_and_release_drag_on_cancel(self):
        backend = Mock()
        backend.bounds.return_value = (100, 200, 20, 20)
        events = []

        def emit(messages):
            events.extend(message.event.mouse.flags for message in messages)
            return len(messages)

        task = WindowTask(backend, Mock(), dpi=Mock(), emit=emit)
        region = {"x": 5, "y": 4, "width": 10, "height": 12}
        frame = (FRAME, (), backend.bounds.return_value, 20, 20, 0, region)
        arguments = {"x": 5, "y": 4, "coordinate_space": "full_window_png"}
        task.pointer("right_click", arguments, 7, frame, lambda: None)
        self.assertEqual(events, [8, 16])
        backend.point.assert_called_with(7, (105, 204))
        events.clear()
        task.pointer("double_click", arguments, 7, frame, lambda: None)
        self.assertEqual(events, [2, 4, 2, 4])
        events.clear()
        with self.assertRaisesRegex(Rejected, "pointer_outside_capture_region"):
            task.pointer("drag", {**arguments, "end_x": 15, "end_y": 7}, 7, frame, lambda: None)
        self.assertEqual(events, [])

        def revoke_mid_drag():
            if events == [2]:
                raise Rejected("native_session_stopped_or_expired")

        with self.assertRaisesRegex(Rejected, "native_session_stopped_or_expired"):
            task.pointer("drag", {**arguments, "end_x": 12, "end_y": 7}, 7, frame, revoke_mid_drag)
        self.assertEqual(events, [2, 4])

    def test_control_click_requires_inspected_frame_and_same_live_target(self):
        backend = Mock()
        backend.gui.IsIconic.return_value = False
        backend.bounds.return_value = (100, 200, 20, 20)
        backend.identity.return_value = target = (10, 20, "synthetic")
        emit = Mock(side_effect=len)
        policy = NativePolicy(DEMO_REF, DEMO_ROW, app_fingerprint(DEMO_ROW), {"click", "inspect"})
        policy.expires = time.time() + 60
        task = WindowTask(backend, policy, dpi=nullcontext, emit=emit)
        task.begin("fixture", "local-application-session", "together")
        task.active = WINDOW
        task.bound[WINDOW] = target
        frame = (FRAME, target, backend.bounds.return_value, 20, 20, time.monotonic(), None)
        control = {"control_id": "uia:1,2", "name": "Fixture button", "enabled": True, "offscreen": False,
                   "screen_point": {"x": 105, "y": 205}}
        backend.inspect.return_value = [control]
        click = {"operation": "click_control", "window_id": WINDOW, "frame": FRAME, "control_id": control["control_id"]}
        inspect = {"operation": "inspect", "window_id": WINDOW}
        check = Mock()

        task.frame = frame
        with self.assertRaisesRegex(Rejected, "inspect_controls_for_current_frame_required"):
            task.execute(click, check)
        emit.assert_not_called()
        self.assertIsNone(task.frame)

        task.frame = frame
        controls = task.execute(inspect, check)["controls"]
        self.assertEqual(controls[0]["click"]["frame"], FRAME)
        self.assertNotIn("screen_point", controls[0])
        backend.inspect.return_value = [{**control, "screen_point": {"x": 106, "y": 205}}]
        with self.assertRaisesRegex(Rejected, "uia_click_target_changed"):
            task.execute(click, check)
        emit.assert_not_called()

        task.frame = frame
        task.execute(inspect, check)
        policy.operations = {"inspect"}
        with self.assertRaisesRegex(Rejected, "owner_grant_action_denied"):
            task.execute(click, check)
        emit.assert_not_called()
        policy.operations = {"inspect", "click"}
        result = task.execute(click, check)
        self.assertEqual(result["action"], "click_control")
        self.assertFalse(result["ui_effect_verified"])
        backend.point.assert_called_once_with(10, (106, 205))
        emit.assert_called_once()
        with self.assertRaisesRegex(Rejected, "fresh_window_frame_required"):
            task.execute(click, check)


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.backend = Mock()
        self.backend.gui.IsIconic.return_value = False
        self.backend.identity.return_value = target = (10, 20, "fixture")
        self.emit = Mock(side_effect=len)
        self.policy = NativePolicy(DEMO_REF, DEMO_ROW, app_fingerprint(DEMO_ROW), {"type_keyboard"})
        self.policy.expires = time.time() + 60
        self.task = WindowTask(self.backend, self.policy, dpi=nullcontext, emit=self.emit)
        self.task.begin("fixture", "local-application-session", "together")
        self.task.active = WINDOW
        self.task.bound[WINDOW] = target

    def test_layout_preflight_and_caps_lock(self):
        import ctypes
        layout = ctypes.windll.user32.GetKeyboardLayout(0)
        for caps in (False, True):
            plan = keyboard_text_plan("aA", layout, caps)
            self.assertEqual([len(chord) for chord in plan], [2, 1] if caps else [1, 2])
        with self.assertRaisesRegex(Rejected, "keyboard_text_character_unavailable"):
            keyboard_text_plan("aé", layout, False)
        for text in ("a\n", "aé", "", "a" * 513):
            self.assertFalse(valid_request({"operation": "type_keyboard", "text": text}))

    def test_keyboard_stops_on_focus_layout_or_caps_change(self):
        target = (100, 101, False)
        for changed in ((200, 101, False), (100, 102, False), (100, 101, True)):
            self.emit.reset_mock()
            self.backend.keyboard_target.side_effect = [target, target, changed]
            with patch("window_core.keyboard_text_plan", return_value=[[(1, 2)], [(3, 4)]]):
                with self.assertRaisesRegex(Rejected, "keyboard_target_changed"):
                    self.task.execute({"operation": "type_keyboard", "text": "ab"}, Mock())
            self.emit.assert_called_once_with([1, 2])

    def test_read_requires_own_permission_and_current_window(self):
        read = {"operation": "read_focused_text", "window_id": WINDOW}
        with self.assertRaisesRegex(Rejected, "owner_grant_action_denied"):
            self.task.execute(read, Mock())
        self.policy.operations = {"read_focused_text"}
        with self.assertRaisesRegex(Rejected, "active_window_required"):
            self.task.execute({**read, "window_id": SECOND}, Mock())
        self.backend.read_focused_text.assert_not_called()
        self.backend.read_focused_text.return_value = {"value": "Sample", "truncated": False}
        self.backend.focused.side_effect = [True, False]
        with self.assertRaisesRegex(Rejected, "window_focus_changed"):
            self.task.execute(read, Mock())

    def test_invalid_readback_and_changed_focus_are_denied(self):
        windows = Windows.__new__(Windows)
        windows.gui = Mock()
        windows.gui.GetAncestor.return_value = 10
        windows.thread_info = Mock(return_value=SimpleNamespace(focus=11))
        windows._accessibility = Mock()
        result = {"value": "Test", "control_id": "uia:1,2", "truncated": False}
        for invalid in ({"value": "x" * 513}, {"control_id": "bad"}, {"truncated": 1}, {"extra": "text"}):
            windows._accessibility.return_value = {**result, **invalid}
            with self.assertRaisesRegex(Rejected, "focused_text_unavailable"):
                windows.read_focused_text(10, 20)
        windows._accessibility.return_value = result
        windows.thread_info.side_effect = [SimpleNamespace(focus=11), SimpleNamespace(focus=12)]
        with self.assertRaisesRegex(Rejected, "window_focus_changed"):
            windows.read_focused_text(10, 20)

    def test_dialog_requires_direct_disabled_verified_owner(self):
        windows = Windows.__new__(Windows)
        windows.gui, windows.process = Mock(), Mock()
        windows.policy = self.policy
        windows.system = Path(".")
        windows.approved_process = Mock(return_value=True)
        windows.gui.GetAncestor.side_effect = lambda hwnd, _: hwnd
        windows.gui.GetWindow.side_effect = lambda hwnd, _: 10 if hwnd == 11 else 0
        windows.gui.GetClassName.side_effect = lambda hwnd: "Editor" if hwnd == 10 else "#32770"
        windows.gui.GetWindowLong.return_value = 0x80000000
        windows.gui.IsWindowEnabled.return_value = False
        windows.process.GetWindowThreadProcessId.return_value = [12, 20]
        apps = self.policy.apps
        with patch("native_backend.native", return_value=lambda *_: 0), \
                patch("native_backend.image_identity", return_value=("fixture.exe", "", 1)), \
                patch("native_backend.ordinary_user_process", return_value=True):
            self.assertIsNone(windows.identity(11, apps))
            self.policy.operations = {"dialogs"}
            dialog = windows.identity(11, apps)
            self.assertEqual(dialog[5], windows.identity(10, apps))
            windows.gui.GetWindow.side_effect = lambda hwnd, _: 12 if hwnd == 11 else 0
            self.assertNotEqual(dialog, windows.identity(11, apps))
            windows.gui.GetWindow.side_effect = lambda hwnd, _: 10 if hwnd == 11 else 0
            windows.gui.IsWindowEnabled.return_value = True
            self.assertIsNone(windows.identity(11, apps))
            windows.gui.IsWindowEnabled.return_value = False
            windows.process.GetWindowThreadProcessId.side_effect = lambda hwnd: (12, hwnd)
            self.assertIsNone(windows.identity(11, apps))
            windows.process.GetWindowThreadProcessId.side_effect = None
            windows.approved_process.return_value = False
            self.assertIsNone(windows.identity(11, apps))

    def test_minimized_restore_rechecks_identity_before_focus(self):
        target = self.task.bound[WINDOW]
        self.task.takeover = True
        self.backend.gui.IsIconic.side_effect = [True, True, False]
        self.backend.restore_minimized.return_value = None
        self.assertTrue(self.task.focus_target(target, self.policy.apps, Mock()))
        self.backend.restore_minimized.assert_called_once_with(10)
        self.backend.focus.assert_not_called()
        self.backend.gui.IsIconic.side_effect = None
        self.backend.gui.IsIconic.return_value = True
        self.backend.identity.side_effect = [target, None, None]
        with self.assertRaisesRegex(Rejected, "window_identity_changed"):
            self.task.focus_target(target, self.policy.apps, Mock())
        self.backend.focus.assert_not_called()

    def test_legacy_settings_and_attended_opt_ins(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            base = {**SCOPE, "identity": app_fingerprint(DEMO_ROW)}
            for extras in ({}, {"read_text": True}, {"dialogs": True}, {"read_text": True, "dialogs": True}):
                settings = {**DEFAULT, "apps": {DEMO_REF: {**base, **extras}}}
                save(path, settings)
                self.assertEqual(load(path), settings)
            for extras in ({"read_text": 1}, {"dialogs": False}, {"read_text": True, "vision": False, "pointer": False}):
                save(path, {**DEFAULT, "apps": {DEMO_REF: {**base, **extras}}})
                with self.assertRaises(ValueError):
                    load(path)


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_regional_capture_pointer_variants_and_scoped_chords_reach_controller(self):
        with tempfile.TemporaryDirectory() as folder:
            gate = model(Path(folder))
            mcp = application_operations(gate)
            ticket = gate.acquire(DEMO_REF)["ticket"]
            region = {"x": 5, "y": 4, "width": 10, "height": 12}
            for action in ("right_click", "double_click", "drag"):
                window = {"ticket": ticket, "window_id": WINDOW, "region": region}
                capture = await mcp.call_tool("capture_window", window)
                receipt = json.loads(capture[0].text)
                self.assertEqual(receipt["region"], region)
                with Image.open(BytesIO(base64.b64decode(capture[1].data))) as image:
                    self.assertEqual(image.size, (10, 12))
                point = {"ticket": ticket, "frame": receipt["frame"], "x": 8, "y": 8}
                if action == "drag":
                    await mcp.call_tool("drag", {**point, "end_x": 12, "end_y": 12})
                else:
                    await mcp.call_tool("mouse", {**point, "action": action})
                self.assertEqual(gate.native.calls[-1]["operation"], action)
                self.assertEqual(gate.native.calls[-1]["coordinate_space"], "full_window_png")
            for chord in ("CTRL+C", "CTRL+V", "CTRL+S", "CTRL+TAB", "CTRL+SHIFT+TAB"):
                response = await mcp.call_tool("press_key", {"ticket": ticket, "key": chord})
                self.assertEqual(json.loads(response[0].text)["status"], "ok")
                self.assertEqual(gate.native.calls[-1]["keys"], chord)

    async def test_emergency_stop_persists_across_real_worker_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            server = Path(__file__).resolve().parents[1] / "src" / "server.py"
            command = StdioServerParameters(command=sys.executable,
                                            args=["-E", "-s", "-B", str(server), "--settings",
                                                  str(root / "settings.json")])
            async with asyncio.timeout(30), stdio_client(command) as streams, ClientSession(*streams) as client:
                await client.initialize()
                self.assertFalse(content(await client.call_tool("status", {}))["emergency_stopped"])
                self.assertTrue(content(await client.call_tool("stop", {}))["emergency_stopped"])
            async with asyncio.timeout(30), stdio_client(command) as streams, ClientSession(*streams) as client:
                await client.initialize()
                self.assertTrue(content(await client.call_tool("status", {}))["emergency_stopped"])
                self.assertEqual(content(await client.call_tool("acquire", {"app": DEMO_REF}))["reason"],
                                 "emergency_stopped")
                tools = {tool.name for tool in (await client.list_tools()).tools}
                self.assertNotIn("reset", tools)
                control = ControlState(root)
                self.assertTrue(control.reset(control.read()[0]))
                self.assertFalse(content(await client.call_tool("status", {}))["emergency_stopped"])
                self.assertEqual(content(await client.call_tool("acquire", {"app": DEMO_REF}))["reason"],
                                 "application_disabled_in_local_settings")

    async def test_ordinary_multicall_mcp_with_stale_frame_and_image_verification(self):
        command = StdioServerParameters(command=sys.executable, args=["-E", "-s", "-B", __file__, "--fixture"])
        async with asyncio.timeout(30), stdio_client(command) as stream, ClientSession(*stream) as client:
            await client.initialize()
            found = content(await client.call_tool("discover_apps", {}))
            self.assertEqual(found["apps"], [{"app": DEMO_REF, "name": "Example Studio", "kind": "packaged"}])
            ticket = content(await client.call_tool("acquire", {"app": DEMO_REF}))["ticket"]
            self.assertEqual(content(await client.call_tool("launch_app", {"ticket": ticket}))["window_id"], WINDOW)
            self.assertEqual(len(content(await client.call_tool("list_windows", {"ticket": ticket}))["windows"]), 2)
            switched = content(await client.call_tool("bind_window", {"ticket": ticket, "window_id": SECOND}))
            self.assertEqual(switched["window_id"], SECOND)
            window = {"ticket": ticket, "window_id": WINDOW}
            frame = content(await client.call_tool("bind_window", window))["frame"]
            point = {"ticket": ticket, "frame": frame, "x": 10, "y": 10}
            self.assertEqual(content(await client.call_tool("mouse", point))["status"], "ok")
            stale = content(await client.call_tool("mouse", point))
            self.assertEqual(stale["reason"], "fresh_window_frame_required")
            frame = content(await client.call_tool("capture_window", window))["frame"]
            self.assertEqual(content(await client.call_tool("mouse", {**point, "frame": frame}))["status"], "ok")
            await client.call_tool("type_text", {"ticket": ticket, "text": "8"})
            self.assertEqual(content(await client.call_tool("press_key", {"ticket": ticket, "key": "Enter"}))["status"], "ok")
            captured = await client.call_tool("capture_window", window)
            with Image.open(BytesIO(base64.b64decode(captured.content[1].data))) as image:
                self.assertEqual(image.getpixel((0, 0)), (7, 8, 56))
            self.assertFalse(content(await client.call_tool("release", {"ticket": ticket}))["active"])
            self.assertEqual(content(await client.call_tool("capture_window", window))["reason"], "native_session_denied")

    async def test_mcp_cancellation_sets_revocation_before_worker_returns(self):
        gate = Mock()
        entered = threading.Event()
        stopped = threading.Event()

        def operate(*args, **kwargs):
            entered.set()
            stopped.wait(4)
            raise Rejected("native_session_stopped_or_expired")

        gate.operate.side_effect = operate
        gate.request_stop.side_effect = stopped.set
        tool = application_operations(gate)
        pending = asyncio.create_task(tool.call_tool("press_key", {"ticket": TICKET, "key": "ENTER"}))
        self.assertTrue(await asyncio.to_thread(entered.wait, 3))
        pending.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await pending
        self.assertTrue(stopped.is_set())


class StandingGrantTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.control = ControlState(self.root)
        self.grants = StandingGrants(self.control)
        self.binding = "a" * 64
        self.scopes = {**SCOPE, "identity": app_fingerprint(DEMO_ROW)}

    def test_grant_reuse_binds_exact_app_identity_scopes_and_verified_connection(self):
        issued = self.grants.issue(DEMO_REF, self.scopes, self.binding, 7)
        restarted = StandingGrants(ControlState(self.root))
        for _ in range(2):
            self.assertEqual(restarted.current(DEMO_REF, self.scopes, self.binding), issued)
            self.assertTrue(restarted.record_lease(DEMO_REF, self.scopes, self.binding, issued))
        self.assertIsNone(restarted.current("b" * 32, self.scopes, self.binding))
        self.assertIsNone(restarted.current(DEMO_REF, self.scopes, "c" * 64))
        self.assertIsNone(restarted.current(DEMO_REF, {**self.scopes, "identity": "d" * 64}, self.binding))
        self.assertIsNone(restarted.current(DEMO_REF, {**self.scopes, "keyboard": False}, self.binding))
        with closing(self.control.connect()) as db:
            self.assertEqual(db.execute("SELECT action FROM standing_events ORDER BY id").fetchall(),
                             [("issued",), ("leased",), ("leased",)])

    def test_revocation_and_reissue_invalidate_an_existing_grant(self):
        first = self.grants.issue(DEMO_REF, self.scopes, self.binding, 1)
        with closing(self.control.connect()) as db:
            original = db.execute("SELECT app, payload, signature FROM standing_grants").fetchone()
        self.grants.revoke(DEMO_REF)
        with closing(self.control.connect()) as db, db:
            db.execute("INSERT INTO standing_grants VALUES (?, ?, ?)", original)
        self.assertIsNone(self.grants.current(DEMO_REF, self.scopes, self.binding))
        second = self.grants.issue(DEMO_REF, self.scopes, self.binding, 1)
        self.assertNotEqual(first["revision"], second["revision"])
        self.assertFalse(self.grants.record_lease(DEMO_REF, self.scopes, self.binding, first))

    def test_persistent_emergency_stop_blocks_new_standing_leases(self):
        grant = self.grants.issue(DEMO_REF, self.scopes, self.binding, 1)
        self.control.stop(source="setup")
        restarted = StandingGrants(ControlState(self.root))
        self.assertFalse(restarted.record_lease(DEMO_REF, self.scopes, self.binding, grant))

    def test_stdio_never_uses_a_standing_grant(self):
        gate = model(self.root)
        gate.standing.issue(DEMO_REF, self.scopes, self.binding, 1)
        with self.assertRaisesRegex(Rejected, "verified_owner_connection_required"):
            gate.acquire(DEMO_REF, approval="standing", connection=(self.binding, int(time.time()) + 60))

    def test_unsigned_expired_and_overlong_grants_fail_closed(self):
        with self.assertRaises(ValueError):
            self.grants.issue(DEMO_REF, self.scopes, self.binding, 31)
        with self.assertRaises(ValueError):
            self.grants.issue(DEMO_REF, {**self.scopes, "desktop": True}, self.binding, 7)
        expiry = self.grants.issue(DEMO_REF, self.scopes, self.binding, 1)["expires"]
        with patch("standing_grants.time.time", return_value=expiry):
            self.assertIsNone(self.grants.current(DEMO_REF, self.scopes, self.binding))
        with closing(self.control.connect()) as db, db:
            db.execute("UPDATE standing_grants SET signature = zeroblob(64) WHERE app = ?", (DEMO_REF,))
        self.assertIsNone(self.grants.current(DEMO_REF, self.scopes, self.binding))


class AppSwitchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.binding = "b" * 64
        self.connection = (self.binding, int(time.time()) + 180)
        self.next_app = app_ref("package", CALCULATOR)
        second_row = {"Name": "Second fixture", "AppID": CALCULATOR, "family": CALCULATOR_FAMILY}
        self.scopes = {DEMO_REF: {**SCOPE, "identity": app_fingerprint(DEMO_ROW)},
                       self.next_app: {"vision": True, "pointer": False, "keyboard": False,
                                       "identity": app_fingerprint(second_row)}}
        settings = root / "settings.json"
        save(settings, {**DEFAULT, "apps": self.scopes})
        self.activity = Mock(available=True, changed=False)
        self.observer = Mock()
        self.observer.desktop.return_value = (1, "default")
        self.enterContext(patch.multiple(
            "session", ordinary_operator_token=Mock(return_value=True), WindowsOwnership=Mock(return_value=self.observer),
            Windows=Mock(side_effect=lambda guard, policy, *_: Mock(interactive=guard, catalog=lambda: policy.catalog,
                                                                   windows=Mock(return_value={}))),
            Activity=Mock(return_value=self.activity), ExclusiveSession=Mock(), CleanupEvidence=Mock(),
            physical_pixels=nullcontext,
        ))
        self.gate = Sessions(settings, root, verifier=SimpleNamespace(binding=self.binding, current=lambda: True),
                             catalog=lambda: {DEMO_REF: DEMO_ROW, self.next_app: second_row})
        self.addCleanup(self.gate.stop)
        self.gate.standing.issue(DEMO_REF, self.scopes[DEMO_REF], self.binding, 1)
        self.first = self.gate.acquire(DEMO_REF, approval="standing", connection=self.connection)["ticket"]

    def switch(self, app, ticket=None, connection=None):
        return self.gate.acquire(app, approval="standing", previous_ticket=ticket or self.first,
                                 connection=connection or self.connection)["ticket"]

    def test_attended_only_permissions_never_extend_standing_sessions(self):
        self.gate.release(self.first)
        grant = {**self.scopes[DEMO_REF], "read_text": True, "dialogs": True}
        save(self.gate.settings, {**DEFAULT, "apps": {DEMO_REF: grant}})
        self.gate.standing.issue(DEMO_REF, grant, self.binding, 1)
        ticket = self.gate.acquire(DEMO_REF, approval="standing", connection=self.connection)["ticket"]
        self.assertFalse({"read_focused_text", "dialogs"} & self.gate.native.policy.operations)
        self.gate.release(ticket)
        with patch("session.approve_on_desktop") as consent:
            self.gate.acquire(DEMO_REF)
        self.assertTrue({"read_focused_text", "dialogs"} <= self.gate.native.policy.operations)
        self.assertIn("read focused editable text", consent.call_args.args[2])

    def test_switch_rotates_tickets_frames_and_scopes_and_returns_to_first_app(self):
        self.gate.standing.issue(self.next_app, self.scopes[self.next_app], self.binding, 1)
        previous = self.gate.native
        previous.task.frame = FRAME
        second = self.switch(self.next_app)
        self.assertNotEqual(self.first, second)
        self.assertIsNone(previous.task.frame)
        self.assertIsNone(self.gate.native.task.frame)
        self.assertIs(self.gate.native.task.activity, self.activity)
        self.activity.close.assert_not_called()
        with self.assertRaisesRegex(Rejected, "native_session_denied"):
            self.gate.operate(self.first, "windows")
        with self.assertRaisesRegex(Rejected, "owner_grant_action_denied"):
            self.gate.operate(second, "click", frame=FRAME, x=5, y=5)
        with self.assertRaisesRegex(Rejected, "window_identity_changed_or_unlisted"):
            self.gate.operate(second, "bind", window_id=WINDOW)
        third = self.switch(DEMO_REF, second)
        self.assertNotIn(third, (self.first, second))
        self.assertEqual(self.gate.native.approved_scopes, self.scopes[DEMO_REF])
        self.assertEqual(self.gate.release(third), {"active": False})
        self.activity.close.assert_called_once()

    def test_unavailable_destination_wrong_owner_and_stale_ticket_leave_original_lease(self):
        with self.assertRaisesRegex(Rejected, "valid_signed_standing_grant_required"):
            self.switch(self.next_app)
        self.gate.retry_after = 0
        self.gate.standing.issue(self.next_app, self.scopes[self.next_app], self.binding, 1)
        with self.assertRaisesRegex(Rejected, "verified_owner_connection_required"):
            self.switch(self.next_app, connection=("c" * 64, self.connection[1]))
        with self.assertRaisesRegex(Rejected, "native_session_denied"):
            self.switch(self.next_app, ticket=TICKET)
        self.assertTrue(self.gate.status()["active"])
        self.assertIs(self.gate.native.task.activity, self.activity)

    def test_stop_during_handoff_closes_transferred_hook_and_denies_new_lease(self):
        self.gate.standing.issue(self.next_app, self.scopes[self.next_app], self.binding, 1)
        source = self.gate.native
        end = source.end_for_switch

        def stop_during_switch(*args):
            activity = end(*args)
            self.gate.emergency_stop()
            return activity

        with patch.object(source, "end_for_switch", side_effect=stop_during_switch):
            with self.assertRaisesRegex(Rejected, "local_application_permission_revoked"):
                self.switch(self.next_app)
        self.assertTrue(self.gate.status()["emergency_stopped"])
        self.assertFalse(self.gate.status()["active"])
        self.activity.close.assert_called_once()

    def test_physical_takeover_after_source_release_denies_destination_lease(self):
        self.gate.standing.issue(self.next_app, self.scopes[self.next_app], self.binding, 1)
        source = self.gate.native
        end = source.end_for_switch

        def interrupt(*args):
            activity = end(*args)
            activity.checkpoint.side_effect = Rejected("user_active")
            return activity

        with patch.object(source, "end_for_switch", side_effect=interrupt):
            with self.assertRaisesRegex(Rejected, "user_active"):
                self.switch(self.next_app)
        self.assertFalse(self.gate.status()["active"])
        self.activity.close.assert_called_once()


class HttpOwnerTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_tools_require_the_enrolled_oauth_owner_and_current_enrolment(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            profile = root / "owner.json"
            issuer, resource = "https://identity.example/", "https://operator.example/mcp"
            profile.write_text(json.dumps({"issuer": issuer, "resource": resource,
                                           "subject": "owner-fixture", "client_id": "connector-fixture",
                                           "jwks_url": issuer + "jwks"}), encoding="utf-8")
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            verifier = OwnerTokenVerifier(profile, get_key=lambda _: SimpleNamespace(key=key.public_key()))
            now = int(time.time())
            valid = {"iss": issuer, "aud": resource, "sub": "owner-fixture", "client_id": "connector-fixture",
                     "jti": "token-fixture", "scope": OWNER_SCOPE, "iat": now - 5, "exp": now + 120}
            request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            accept = {"Accept": "application/json, text/event-stream"}

            def token(claims, *, kind="at+jwt", signing_key=key):
                return jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "fixture", "typ": kind})

            async def invoke(http, credential, message=request):
                return await http.post("/mcp", json=message, headers={**accept, "Authorization": "Bearer " + credential})

            async def tool(http, name, arguments):
                message = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}}
                reply = await invoke(http, token(valid), message)
                self.assertEqual(reply.status_code, 200, reply.text)
                return json.loads(reply.json()["result"]["content"][0]["text"])

            self.assertIsNotNone(await verifier.verify_token(token(valid)))
            gate = model(root, verifier=verifier)
            app = application_operations(gate, verifier=verifier).streamable_http_app()
            async with app.router.lifespan_context(app), AsyncClient(
                    transport=ASGITransport(app), base_url="http://127.0.0.1:8000") as http:
                anonymous = await http.post("/mcp", json=request, headers=accept)
                self.assertEqual(anonymous.status_code, 401)
                metadata = await http.get("/.well-known/oauth-protected-resource/mcp")
                self.assertEqual(metadata.status_code, 200)
                self.assertEqual(metadata.json()["resource"], resource)
                self.assertEqual(metadata.json()["authorization_servers"], [issuer])
                for changes in ({"sub": "different-owner"}, {"client_id": "different-connector"},
                                {"iss": "https://other.example/"}, {"aud": "https://other.example/mcp"},
                                {"scope": "unrelated"}, {"exp": now - 1}, {"exp": now + 901}):
                    with self.subTest(field=next(iter(changes))):
                        self.assertEqual((await invoke(http, token({**valid, **changes}))).status_code, 401)
                self.assertEqual((await invoke(http, token(valid, kind="JWT"))).status_code, 401)
                other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
                self.assertEqual((await invoke(http, token(valid, signing_key=other_key))).status_code, 401)
                permitted = await invoke(http, token(valid))
                self.assertEqual(permitted.status_code, 200, permitted.text)
                self.assertTrue({"acquire", "switch_app"} <= {entry["name"] for entry in permitted.json()["result"]["tools"]})
                selected = {"app": DEMO_REF, "approval": "standing"}
                self.assertEqual((await tool(http, "acquire", selected))["reason"], "valid_signed_standing_grant_required")
                saved = {**SCOPE, "identity": app_fingerprint(DEMO_ROW)}
                gate.standing.issue(DEMO_REF, saved, verifier.owner.binding, 1)
                gate.retry_after = 0
                for _ in range(2):
                    lease = await tool(http, "acquire", selected)
                    self.assertEqual(lease["approval"], "standing")
                    self.assertTrue(gate.native.standing)
                    await tool(http, "release", {"ticket": lease["ticket"]})
                lease = await tool(http, "acquire", selected)
                denied_switch = await tool(http, "switch_app", {"ticket": lease["ticket"], "app": "b" * 32})
                self.assertEqual(denied_switch["reason"], "application_disabled_in_local_settings")
                gate.standing.revoke(DEMO_REF)
                denied = await tool(http, "list_windows", {"ticket": lease["ticket"]})
                self.assertEqual(denied["reason"], "native_session_denied")
                await tool(http, "stop", {})
                gate.standing.issue(DEMO_REF, saved, verifier.owner.binding, 1)
                self.assertEqual((await tool(http, "acquire", selected))["reason"], "emergency_stopped")
                profile.unlink()
                self.assertEqual((await invoke(http, token(valid))).status_code, 401)


class LocalPairingTests(unittest.IsolatedAsyncioTestCase):
    async def test_pair_once_restore_connection_refresh_and_revoke(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tunnel = "tunnel_" + "a" * 32
            prompt = Mock(return_value=True)
            pair = LocalPairing(ControlState(root), tunnel, arm=True, consent=prompt)
            client = model(root, verifier=pair)
            app = pair.http_app(application_operations(client, verifier=pair, provider=pair))
            proof = "a" * 43
            challenge = base64.urlsafe_b64encode(sha256(proof.encode()).digest()).decode().rstrip("=")
            callback = "https://chatgpt.com/connector/oauth/example"
            params = {"response_type": "code", "redirect_uri": callback, "state": "test-state",
                      "code_challenge_method": "S256", "code_challenge": challenge,
                      "scope": "operator:control offline_access", "resource": pair.tunnel_resource}

            async def call_tool(http, access, name, arguments):
                return await http.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                     "params": {"name": name, "arguments": arguments}},
                                       headers={"Accept": "application/json, text/event-stream",
                                                "Authorization": "Bearer " + access})

            def result(response):
                return json.loads(response.json()["result"]["content"][0]["text"])

            async with app.router.lifespan_context(app), AsyncClient(
                    transport=ASGITransport(app), base_url=pair.origin) as http:
                metadata = await http.get("/.well-known/oauth-authorization-server")
                self.assertEqual(metadata.json()["registration_endpoint"], pair.origin + "/register")
                resource = await http.get("/.well-known/oauth-protected-resource/mcp")
                self.assertEqual(resource.json()["authorization_servers"], [metadata.json()["issuer"]])
                self.assertEqual(metadata.json()["issuer"], pair.origin)
                self.assertIn("none", metadata.json()["token_endpoint_auth_methods_supported"])
                denied = await http.get("/authorize", headers={"Host": "elsewhere.example"})
                self.assertEqual(denied.status_code, 400)
                registration = await http.post("/register", json={
                    "redirect_uris": [callback], "token_endpoint_auth_method": "none",
                    "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]})
                self.assertEqual(registration.status_code, 201, registration.text)
                params["client_id"] = registration.json()["client_id"]
                refused = await http.get("/authorize", params={**params, "resource": "https://different.example/mcp"})
                self.assertEqual(parse_qs(urlsplit(refused.headers["location"]).query)["error"], ["access_denied"])
                self.assertFalse(prompt.called)
                approved = await http.get("/authorize", params=params)
                self.assertEqual(approved.status_code, 302, approved.text)
                redirect = parse_qs(urlsplit(approved.headers["location"]).query)
                self.assertEqual(redirect.get("state"), ["test-state"])
                exchange = {"grant_type": "authorization_code", "client_id": params["client_id"],
                            "redirect_uri": callback, "code": redirect["code"][0], "code_verifier": proof}
                wrong = await http.post("/token", data={**exchange, "code_verifier": "b" * 43})
                self.assertEqual(wrong.status_code, 400)
                exchanged = await http.post("/token", data=exchange)
                self.assertEqual(exchanged.status_code, 200, exchanged.text)
                initial = exchanged.json()
                self.assertEqual((await http.post("/token", data=exchange)).status_code, 400)
                scopes = {**SCOPE, "identity": app_fingerprint(DEMO_ROW)}
                client.standing.issue(DEMO_REF, scopes, pair.binding, 1)
                first = result(await call_tool(http, initial["access_token"], "acquire",
                                               {"app": DEMO_REF, "approval": "standing"}))
                self.assertEqual(first.get("approval"), "standing", first)
                await call_tool(http, initial["access_token"], "release", {"ticket": first["ticket"]})

            reconnected = LocalPairing(ControlState(root), tunnel, consent=prompt)
            new_gate = model(root, verifier=reconnected)
            app = reconnected.http_app(application_operations(new_gate, verifier=reconnected, provider=reconnected))
            async with app.router.lifespan_context(app), AsyncClient(
                    transport=ASGITransport(app), base_url=reconnected.origin) as http:
                refresh = {"grant_type": "refresh_token", "client_id": params["client_id"],
                           "refresh_token": initial["refresh_token"]}
                tokens = await http.post("/token", data=refresh)
                self.assertEqual(tokens.status_code, 200, tokens.text)
                self.assertEqual((await http.post("/token", data=refresh)).status_code, 400)
                second = tokens.json()["access_token"]
                new_lease = result(await call_tool(http, second, "acquire", {"app": DEMO_REF, "approval": "standing"}))
                self.assertEqual(new_lease.get("approval"), "standing", new_lease)
                self.assertTrue(new_gate.native.standing)
                prompt.assert_called_once_with()
                await call_tool(http, second, "release", {"ticket": new_lease["ticket"]})
                reconnected.revoke()
                denied = await call_tool(http, second, "acquire", {"app": DEMO_REF, "approval": "standing"})
                self.assertEqual(denied.status_code, 401)


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture"]:
        with tempfile.TemporaryDirectory() as temporary:
            application_operations(model(Path(temporary))).run(transport="stdio")
    else:
        unittest.main(verbosity=2)
