"""Typed MCP tools for explicitly authorised Windows applications."""

import os

if __name__ == "__main__":
    system_env = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "PATH", "TEMP", "TMP",
                  "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROCESSOR_ARCHITECTURE"}
    for name in tuple(os.environ):
        if name.upper() not in system_env:
            del os.environ[name]

import argparse
import json
from pathlib import Path
from secrets import token_hex
import socket
import subprocess
import tempfile
import threading
import time
from typing import Annotated, Literal

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.types import ImageContent, TextContent, ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from catalog import InstalledApplicationCatalog
from control_state import ControlState
from session import NativeSession, public_reason
from settings import app_root, authorised, exclusive, identity_matches, load
from standing_grants import StandingGrants
from window_core import CONTROL_ID, Rejected


Ticket = Annotated[str, Field(min_length=43, max_length=43, description="Current local approval ticket from acquire. Return it only to this Operator instance.")]
Window = Annotated[str, Field(pattern=r"^[0-9]{1,12}:[0-9]{1,12}$", description="Window ID returned by launch_app or list_windows for this lease.")]
Frame = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$", description="Fresh screenshot frame from capture_window or bind_window. Recapture on expiry.")]
Coordinate = Annotated[int, Field(ge=0, lt=8192)]
App = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$", description="App reference from discover_apps for an individually authorised app.")]
Folder = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,31}$", description="Owner-defined folder alias.")]
RelativePath = Annotated[str, Field(min_length=1, max_length=220, description="Relative path with slash separators.")]


class CaptureRegion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    x: Annotated[int, Field(ge=0, lt=2560)]
    y: Annotated[int, Field(ge=0, lt=1440)]
    width: Annotated[int, Field(gt=0, le=2560)]
    height: Annotated[int, Field(gt=0, le=1440)]


class Sessions:
    def __init__(self, settings, workspace, *, create=NativeSession, catalog=None, verifier=None):
        self.settings = settings
        self.workspace = workspace
        self.control = ControlState(settings.parent)
        self.standing = StandingGrants(self.control)
        self.control_failed = False
        self.create = create
        self.verifier = verifier
        self.catalog = catalog or InstalledApplicationCatalog().catalog
        self.lock = threading.RLock()
        self.native = None
        self.pending = False
        self.pending_local_consent = False
        self.generation = 0
        self.retry_after = 0

    def settings_match(self, settings):
        try:
            return load(self.settings) == settings
        except (OSError, ValueError):
            return False

    def discovery(self):
        catalog = self.catalog()
        grants = authorised(load(self.settings), catalog)
        apps = [{"app": ref, "name": row["Name"], "kind": "packaged" if "family" in row else "desktop"}
                for ref, grant in grants.items() if (row := catalog.get(ref)) and identity_matches(row, grant)]
        return {"apps": sorted(apps, key=lambda item: (item["name"].casefold(), item["app"])),
                "requires_local_app_selection": not apps}

    def acquire(self, app, *, approval="attended", connection=None, previous_ticket=None):
        standing = approval == "standing"
        if standing and (self.verifier is None or connection is None
                         or connection[0] != self.verifier.binding or connection[1] <= time.time()):
            raise Rejected("verified_owner_connection_required")
        binding = connection[0] if standing else None
        record = None
        switching = previous_ticket is not None
        with self.lock:
            revision, stopped = self.control.read()
            if self.control_failed or stopped:
                raise Rejected("emergency_stopped")
            if self.pending or (not switching and self.native and self.native.status()["active"]):
                raise Rejected("application_session_busy")
            if switching and (not standing or self.native is None):
                raise Rejected("native_session_denied")
            if time.monotonic() < self.retry_after:
                raise Rejected("wait_before_requesting_consent_again")
            settings = load(self.settings)
            if settings["version"] == 2 and app not in settings["apps"]:
                raise Rejected("application_disabled_in_local_settings")
            self.pending = True
            self.pending_local_consent = not standing
            generation = self.generation
            previous = self.native if switching else None

        def revoked():
            if self.control_failed or self.generation != generation:
                return True
            if self.verifier is not None and not self.verifier.current():
                return True
            if standing and (connection[1] <= time.time() or self.verifier.binding != binding
                             or self.standing.current(app, grant, binding) != record):
                return True
            try:
                return self.control.read() != (revision, False) or not self.settings_match(settings)
            except RuntimeError:
                return True

        native = handoff = None
        try:
            catalog = self.catalog()
            grant = authorised(settings, catalog).get(app)
            if grant is None:
                raise Rejected("application_disabled_in_local_settings")
            row = catalog.get(app)
            if not identity_matches(row, grant):
                raise Rejected("approved_application_identity_changed")
            duration = settings["lease_seconds"]
            if standing:
                record = self.standing.current(app, grant, binding)
                if record is None:
                    raise Rejected("valid_signed_standing_grant_required")
                duration = min(duration, int(min(record["expires"], connection[1]) - time.time()))
                if duration <= 0:
                    raise Rejected("standing_grant_or_connection_expired")
            if revoked():
                raise Rejected("local_application_permission_revoked")
            if previous is not None:
                handoff = previous.end_for_switch(previous_ticket, app)
                if revoked():
                    raise Rejected("local_application_permission_revoked")
            folder = self.workspace / token_hex(16)
            folder.mkdir()
            native = self.create(app, row, folder, scopes=grant, duration=duration, revoked=revoked, standing=standing)
            with self.lock:
                if revoked() or (previous is not None and native.epoch != previous.epoch):
                    raise Rejected("local_application_permission_revoked")
                self.native = native
            if handoff is None:
                ticket = native.acquire()
            else:
                transferred, handoff = handoff, None
                ticket = native.acquire(activity=transferred)
            if standing and (revoked() or not self.standing.record_lease(app, grant, binding, record)):
                raise Rejected("standing_grant_or_audit_unavailable")
            return {"ticket": ticket, "app": app, "lease_seconds": duration, "approval": approval}
        except BaseException:
            if native is not None:
                native.stop()
            with self.lock:
                self.retry_after = time.monotonic() + 8
            raise
        finally:
            try:
                if handoff is not None:
                    handoff.close()
            finally:
                with self.lock:
                    self.pending = False

    def get(self):
        with self.lock:
            if self.native is None:
                raise Rejected("native_session_denied")
            return self.native

    def operate(self, ticket, operation, **arguments):
        return self.get().operate(ticket, {"operation": operation, **arguments})

    def launch(self, ticket):
        native = self.get()
        discovered = native.operate(ticket, {"operation": "discover"})["apps"]
        if len(discovered) != 1:
            raise Rejected("approved_application_identity_unavailable_or_ambiguous")
        return native.operate(ticket, {"operation": "launch", "app_id": discovered[0]["app_id"]})

    def release(self, ticket):
        self.get().release(ticket)
        return {"active": False}

    def request_stop(self):
        with self.lock:
            self.generation += 1
            native = self.native
            if native:
                native.request_stop()
            return native

    def stop(self):
        native = self.request_stop()
        if native:
            native.stop()
        return {"active": False}

    def emergency_stop(self):
        native = None
        try:
            with self.lock:
                native = self.request_stop()
                try:
                    self.control.stop(source="mcp")
                except RuntimeError:
                    self.control_failed = True
                    raise Rejected("emergency_stop_persistence_unavailable") from None
        finally:
            if native:
                native.stop()
        return {"active": False, "emergency_stopped": True}

    def status(self):
        with self.lock:
            _, stopped = self.control.read()
            stopped = stopped or self.control_failed
            return {"active": bool(not stopped and self.native and self.native.status()["active"]),
                    "emergency_stopped": stopped,
                    "awaiting_local_consent": self.pending and self.pending_local_consent,
                    "transport": "http" if self.verifier is not None else "stdio"}


def render(response):
    result = dict(response)
    png = result.pop("png_base64", None)
    content = [TextContent(type="text", text=json.dumps({"status": "ok", **result}))]
    if png is not None:
        content.append(ImageContent(type="image", mimeType="image/png", data=png))
    return content


def application_operations(session, *, verifier=None, provider=None, port=8000):
    if verifier is None:
        mcp = FastMCP("Windows Operator")
    else:
        mcp = FastMCP("Windows Operator", host="127.0.0.1", port=port, stateless_http=True, json_response=True,
                      max_request_body_size=65536, auth=verifier.auth_settings(),
                      auth_server_provider=provider, token_verifier=verifier if provider is None else None)
    observe = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    mutate = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)

    async def call(function, *args, **kwargs):
        try:
            def worker():
                return function(*args, **kwargs)
            return render(await anyio.to_thread.run_sync(worker, abandon_on_cancel=True))
        except anyio.get_cancelled_exc_class():
            session.request_stop()
            raise
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            reason = public_reason(error)
            recovery = ({"next": "Call capture_window again and choose a point from the current PNG."}
                        if reason in {"fresh_window_frame_required", "window_geometry_changed"} else {})
            return [TextContent(type="text", text=json.dumps({"status": "denied", "reason": reason, **recovery}))]

    @mcp.tool(structured_output=False, annotations=observe)
    async def discover_apps() -> list[TextContent | ImageContent]:
        """List approved installed apps only. Other apps are discovered and authorised in local Windows Setup."""
        return await call(session.discovery)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def acquire(app: App, approval: Literal["attended", "standing"] = "attended") -> list[TextContent | ImageContent]:
        """Acquire one approved app. Standing requires an enrolled connection and a valid local signature.
        Attended shows one local Windows prompt. Do not retry a declined or pending prompt.
        """
        connection = verifier.request_binding() if approval == "standing" and verifier is not None else None
        return await call(session.acquire, app, approval=approval, connection=connection)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def launch_app(ticket: Ticket) -> list[TextContent | ImageContent]:
        """Launch the approved app once or find an existing window. If it is starting, list windows instead of relaunching."""
        return await call(session.launch, ticket)

    @mcp.tool(structured_output=False, annotations=observe)
    async def list_windows(ticket: Ticket) -> list[TextContent | ImageContent]:
        """List approved app windows. Eligible attended dialogs include their owner window ID."""
        return await call(session.operate, ticket, "windows")

    @mcp.tool(structured_output=False, annotations=mutate)
    async def bind_window(ticket: Ticket, window_id: Window, capture: bool = True) -> list[TextContent | ImageContent]:
        """Select and focus a listed app window. Select a different listed window to switch. Optionally capture it."""
        return await call(session.operate, ticket, "bind_capture" if capture else "bind", window_id=window_id)

    @mcp.tool(structured_output=False, annotations=observe)
    async def capture_window(ticket: Ticket, window_id: Window, region: CaptureRegion | None = None) -> list[TextContent | ImageContent]:
        """Capture the bound window or a rectangular region in full-window PNG pixels, with a one-use frame."""
        arguments = {"region": region.model_dump()} if region is not None else {}
        return await call(session.operate, ticket, "capture", window_id=window_id, **arguments)

    @mcp.tool(structured_output=False, annotations=observe)
    async def inspect_controls(ticket: Ticket, window_id: Window) -> list[TextContent | ImageContent]:
        """Inspect visible accessibility controls in the bound foreground window of an attended vision session."""
        return await call(session.operate, ticket, "inspect", window_id=window_id)

    @mcp.tool(structured_output=False, annotations=observe)
    async def read_focused_text(ticket: Ticket, window_id: Window) -> list[TextContent | ImageContent]:
        """Read up to 512 characters from the focused editable field. Requires attended read permission."""
        return await call(session.operate, ticket, "read_focused_text", window_id=window_id)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def click_control(ticket: Ticket, window_id: Window, frame: Frame,
                            control_id: Annotated[str, Field(pattern=f"^{CONTROL_ID}$", max_length=128)]) -> list[TextContent | ImageContent]:
        """Click a verified control from inspect_controls on the current frame. Requires attended vision and mouse."""
        return await call(session.operate, ticket, "click_control", window_id=window_id, frame=frame, control_id=control_id)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def mouse(ticket: Ticket, frame: Frame, x: Coordinate, y: Coordinate,
                    action: Literal["click", "right_click", "double_click", "move", "scroll"] = "click",
                    amount: Annotated[int, Field(ge=-6, le=6)] = 1) -> list[TextContent | ImageContent]:
        """Use a fresh frame and full-window PNG pixels. Add the region's x and y offsets when using a cropped PNG."""
        position = {"frame": frame, "x": x, "y": y, "coordinate_space": "full_window_png"}
        if action == "scroll":
            position["amount"] = amount
        return await call(session.operate, ticket, action, **position)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def drag(ticket: Ticket, frame: Frame, x: Coordinate, y: Coordinate,
                   end_x: Coordinate, end_y: Coordinate) -> list[TextContent | ImageContent]:
        """Drag between two visible points in the same bound app. Use full-window PNG pixels from one fresh frame."""
        return await call(session.operate, ticket, "drag", frame=frame, x=x, y=y, end_x=end_x, end_y=end_y,
                          coordinate_space="full_window_png")

    @mcp.tool(structured_output=False, annotations=mutate)
    async def type_text(ticket: Ticket, text: Annotated[str, Field(min_length=1, max_length=512)]) -> list[TextContent | ImageContent]:
        """Type printable text in the currently bound and focused app. Capture afterward to check what appeared."""
        return await call(session.operate, ticket, "type", text=text)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def type_keyboard(
        ticket: Ticket, text: Annotated[str, Field(min_length=1, max_length=512)]
    ) -> list[TextContent | ImageContent]:
        """Type printable ASCII using the focused app's keyboard layout. Requires keyboard permission."""
        return await call(session.operate, ticket, "type_keyboard", text=text)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def press_key(ticket: Ticket, key: Annotated[str, Field(min_length=1, max_length=14)]) -> list[TextContent | ImageContent]:
        """Press one app-scoped key or shortcut, such as ENTER, ESC, TAB, CTRL+A, CTRL+C, CTRL+V, CTRL+F, CTRL+S or CTRL+Z."""
        return await call(session.operate, ticket, "keys", keys=key.strip().upper())

    @mcp.tool(structured_output=False, annotations=mutate)
    async def release(ticket: Ticket) -> list[TextContent | ImageContent]:
        """End the approval identified by this Operator's ticket and clear all frames. The app stays open."""
        return await call(session.release, ticket)

    @mcp.tool(structured_output=False, annotations=mutate)
    async def stop() -> list[TextContent | ImageContent]:
        """Latch emergency stop and revoke pending and active permission. Only local Windows Settings can restore control."""
        return await call(session.emergency_stop)

    @mcp.tool(structured_output=False, annotations=observe)
    async def status() -> list[TextContent | ImageContent]:
        """Check this worker's emergency stop latch and whether Windows consent is active or pending."""
        return await call(session.status)

    if verifier is not None:
        @mcp.tool(structured_output=False, annotations=mutate)
        async def switch_app(ticket: Ticket, app: App) -> list[TextContent | ImageContent]:
            """Switch between independently trusted apps on this paired connection. Pass the current standing ticket.

            The old ticket and its frames are retired. Use the returned ticket to launch or find, bind and capture
            the destination app before sending input. The previous app stays open.
            """
            return await call(session.acquire, app, approval="standing", connection=verifier.request_binding(),
                              previous_ticket=ticket)

        from folder_explorer import ExplorerFolders
        from folder_operations import FolderOperations

        folders = FolderOperations(session.control, lambda: None if session.control_failed else verifier.binding)
        explorer = ExplorerFolders(folders, session.workspace, lambda: session.status()["active"])

        @mcp.tool(structured_output=False, annotations=observe)
        async def discover_folders() -> list[TextContent | ImageContent]:
            """List signed folder aliases and allowed operations for this paired connection."""
            return await call(folders.discover, verifier.request_binding())

        @mcp.tool(structured_output=False, annotations=observe)
        async def inspect_folder(folder: Folder, operation: Literal["list", "read", "file_info"],
                                 path: RelativePath = ".", offset: Annotated[int, Field(ge=0, le=2000)] = 0
                                 ) -> list[TextContent | ImageContent]:
            """List a granted folder, read bounded UTF-8 text, or get a file SHA-256."""
            return await call(folders.execute, folder, operation, verifier.request_binding(), path, "", "", "", "", offset)

        @mcp.tool(structured_output=False, annotations=mutate)
        async def change_folder(folder: Folder, operation: Literal["mkdir", "create", "edit", "restore", "copy", "move"],
                                path: RelativePath, destination: RelativePath = ".",
                                expected_sha256: Annotated[str, Field(max_length=64)] = "",
                                text: Annotated[str, Field(max_length=49152)] = "",
                                backup_id: Annotated[str, Field(max_length=32)] = "") -> list[TextContent | ImageContent]:
            """Use the exact folder grant. Edits and transfers need a fresh SHA-256. Move also renames within the folder."""
            return await call(folders.execute, folder, operation, verifier.request_binding(), path, destination,
                              expected_sha256, text, backup_id, 0)

        @mcp.tool(structured_output=False, annotations=mutate)
        async def explorer_folder(folder: Folder, operation: Literal["open", "navigate", "inspect", "open_document", "close"],
                                  path: RelativePath = ".") -> list[TextContent | ImageContent]:
            """Use one dedicated Explorer tab. Navigation accepts only relative paths in the granted folder."""
            return await call(explorer.execute, folder, operation, verifier.request_binding(), path)

    return mcp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", type=Path, default=app_root() / "settings.json")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--owner-auth", type=Path, help="Local enrolment file for owner-authenticated loopback HTTP MCP.")
    modes.add_argument("--pairing-profile", type=Path, help="Setup's local single-owner pairing profile.")
    parser.add_argument("--port", type=int, default=8000, help="Loopback port for HTTP MCP.")
    parser.add_argument("--bound-file", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    verifier = provider = None
    if args.owner_auth:
        from owner_auth import OwnerTokenVerifier

        if not 1024 <= args.port <= 65535:
            parser.error("Choose a loopback port between 1024 and 65535.")
        verifier = OwnerTokenVerifier(args.owner_auth)
    with exclusive(args.settings.parent / "server.lock"), tempfile.TemporaryDirectory(prefix="window-operator-") as workspace:
        if args.pairing_profile:
            from local_pairing import LocalPairing

            with args.pairing_profile.open("rb") as stream:
                profile = json.loads(stream.read(1024))
            if (not isinstance(profile, dict) or set(profile) != {"tunnel", "arm"}
                    or type(profile["tunnel"]) is not str or type(profile["arm"]) is not bool
                    or not 1024 <= args.port <= 65535):
                parser.error("Invalid local pairing profile.")
            provider = verifier = LocalPairing(ControlState(args.settings.parent), profile["tunnel"],
                                               port=args.port, arm=profile["arm"])
        session = Sessions(args.settings, Path(workspace), verifier=verifier)
        try:
            mcp = application_operations(session, verifier=verifier, provider=provider, port=args.port)
            if verifier is None:
                mcp.run(transport="stdio")
            else:
                import uvicorn

                app = provider.http_app(mcp) if provider else mcp.streamable_http_app()
                config = uvicorn.Config(app, host="127.0.0.1", port=args.port,
                                        proxy_headers=False, access_log=False)
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                    listener.bind(("127.0.0.1", args.port))
                    listener.listen()
                    if args.bound_file is not None:
                        args.bound_file.touch(exist_ok=False)
                    uvicorn.Server(config).run(sockets=[listener])
        finally:
            session.stop()


if __name__ == "__main__":
    main()
