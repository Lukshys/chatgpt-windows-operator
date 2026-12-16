"""Test MCP schema, fail-closed permissions and v9 window guards with inert Windows boundaries."""

import asyncio
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from native_backend import Windows
from connect import clear_connection, load_connection, save_connection
from server import Sessions, application_operations
from session import NativePolicy, NativeSession, PROFILES
from settings import DEFAULT, load, save
from window_core import Rejected, WindowTask, valid_request


TICKET = "A" * 43
FRAME = "a" * 32
WINDOW = "10:20"
SECOND = "11:20"
CALCULATOR = PROFILES["calculator"][1] + "!App"


class MockNative:
    def __init__(self, profiles, folder, *, scopes, duration, revoked):
        self.active = False
        self.calls = []
        self.revoked = revoked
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
            return {"apps": [{"app_id": "a" * 32}]}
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
                return {"frame": FRAME, "window_id": request["window_id"],
                        "png_base64": base64.b64encode(data.getvalue()).decode()}
        if op == "click":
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
    save(path, {**DEFAULT, "apps": {"calculator": {"vision": True, "pointer": True, "keyboard": True}}})


def model(path):
    settings = path / "settings.json"
    configured(settings)
    return Sessions(settings, path, create=MockNative, catalog=lambda: {"fixture": {"AppID": CALCULATOR}})


def content(result):
    return json.loads(result.content[0].text)


class ControllerTests(unittest.TestCase):
    def test_policy_only_accepts_exact_package_family(self):
        approved = {"Name": "Calculator", "AppID": CALCULATOR}
        policy = NativePolicy(["calculator"], {"approved": approved,
                                                   "other": {"AppID": "Other!Calculator", "Name": "Calculator"}})
        self.assertEqual(set(policy.apps), {CALCULATOR})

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
        backend.process.GetWindowThreadProcessId.return_value = (12, 34)
        with patch("native_backend.native", return_value=lambda *_: 0), patch("native_backend.image_identity", return_value=("fixture.exe", "fixture", 1)):
            for name, owner in (("#32770", 0), ("ApplicationFrameWindow", 5)):
                backend.gui.GetClassName.return_value = name
                backend.gui.GetWindow.return_value = owner
                self.assertIsNone(backend.identity(6, {CALCULATOR: {"family": CALCULATOR.split("!", 1)[0]}}))

    def test_settings_reject_pointer_without_vision(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            save(path, {**DEFAULT, "apps": {"calculator": {"vision": False, "pointer": True, "keyboard": True}}})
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
                gate.acquire("notepad")
            ticket = gate.acquire("calculator")["ticket"]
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
                    gate.acquire("calculator")
                except Rejected as error:
                    result.append(str(error))

            gate.create = ask
            worker = threading.Thread(target=acquire)
            worker.start()
            try:
                self.assertTrue(pending.wait(3))
                gate.stop()
            finally:
                resume.set()
                worker.join(5)
            self.assertEqual(result, ["local_application_permission_revoked"])
            self.assertFalse(gate.status()["active"])

    def test_expired_lease_never_reaches_native_guard(self):
        native = NativeSession.__new__(NativeSession)
        native.stopped = threading.Event()
        native.active, native.deadline = True, 0
        native.verify_desktop = Mock()
        with self.assertRaisesRegex(Rejected, "native_session_stopped_or_expired"):
            native.checkpoint()
        native.verify_desktop.assert_not_called()


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_ordinary_multicall_mcp_with_stale_frame_and_image_verification(self):
        command = StdioServerParameters(command=sys.executable, args=["-E", "-s", "-B", __file__, "--fixture"])
        async with asyncio.timeout(30), stdio_client(command) as stream, ClientSession(*stream) as client:
            await client.initialize()
            found = content(await client.call_tool("discover_apps", {}))
            self.assertTrue(found["apps"][0]["installed"])
            ticket = content(await client.call_tool("acquire", {"app": "calculator"}))["ticket"]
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


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture"]:
        with tempfile.TemporaryDirectory() as temporary:
            application_operations(model(Path(temporary))).run(transport="stdio")
    else:
        unittest.main(verbosity=2)
