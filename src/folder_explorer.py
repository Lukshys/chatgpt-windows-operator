"""A dedicated, single-tab Explorer view for a signed folder grant."""

from base64 import b64encode
from contextlib import contextmanager
import os
from pathlib import Path
from secrets import token_hex
import subprocess
from tempfile import mkdtemp
import threading
import time

import pythoncom
import pywintypes
import win32com.client
import win32gui

from folder_operations import checked_text, data_path, listing
from folder_paths import MAX_TEXT_BYTES, TEXT_TYPES, pin_directory, pin_file, relative
from ownership import WindowsOwnership
from session import ordinary_operator_token


CLASSES = {"CabinetWClass", "ExploreWClass"}
TAB_PROBE = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$window = [Windows.Automation.AutomationElement]::FromHandle([IntPtr][long]$env:OPERATOR_EXPLORER_WINDOW)
$kind = [Windows.Automation.AutomationElement]::ControlTypeProperty
$condition = [Windows.Automation.PropertyCondition]::new($kind,[Windows.Automation.ControlType]::TabItem)
$window.FindAll([Windows.Automation.TreeScope]::Descendants,$condition).Count
"""


@contextmanager
def apartment():
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def single_tab(hwnd):
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    environment = {**os.environ, "OPERATOR_EXPLORER_WINDOW": str(hwnd)}
    command = b64encode(TAB_PROBE.encode("utf-16-le")).decode("ascii")
    result = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                            env=environment, stdin=subprocess.DEVNULL, capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=8, check=True)
    return result.stdout.strip() == b"1"


class ExplorerFolders:
    def __init__(self, folders, workspace, app_active=lambda: False):
        self.folders = folders
        self.workspace = workspace
        self.app_active = app_active
        self.windows = WindowsOwnership()
        self.shell = Path(os.environ["SystemRoot"]) / "explorer.exe"
        self.owned = {}
        self.lock = threading.Lock()

    def native_windows(self):
        found = {}
        desktop = self.windows.desktop()
        for window in win32com.client.Dispatch("Shell.Application").Windows():
            try:
                hwnd = int(window.HWND)
                if (Path(str(window.FullName)) != self.shell or not win32gui.IsWindowVisible(hwnd)
                        or win32gui.GetClassName(hwnd) not in CLASSES):
                    continue
                identity = self.windows.window(hwnd)
                if not identity or identity[-1] != desktop[0]:
                    continue
                try:
                    location = str(window.Document.Folder.Self.Path)
                except (pywintypes.com_error, AttributeError):
                    location = ""
                found.setdefault(hwnd, []).append((identity, location, window))
            except (OSError, pywintypes.error, pywintypes.com_error, AttributeError):
                continue
        return found

    def current(self, alias, revision, expected=None):
        owned = self.owned.get(alias)
        if not owned:
            raise ValueError("open_a_scoped_explorer_window")
        hwnd, identity, marker, location, binding = owned
        rows = self.native_windows().get(hwnd, [])
        if (binding != revision or len(rows) != 1 or rows[0][0] != identity
                or not self.windows.matches(hwnd, marker) or not single_tab(hwnd)):
            raise ValueError("explorer_window_or_tabs_changed")
        if Path(rows[0][1]) != (expected if expected is not None else location):
            raise ValueError("explorer_location_changed")
        rows = self.native_windows().get(hwnd, [])
        if len(rows) != 1 or rows[0][0] != identity or Path(rows[0][1]) != (expected or location):
            raise ValueError("explorer_location_changed")
        return rows[0][2], owned

    def launch(self, alias, revision, target, check):
        if alias in self.owned:
            if win32gui.IsWindow(self.owned[alias][0]):
                raise ValueError("close_the_existing_scoped_window_first")
            self.owned.pop(alias)
        previous = set(self.native_windows())
        check()
        subprocess.Popen(f'"{self.shell}" /n,"{target}"', executable=str(self.shell),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            check()
            new = [(hwnd, rows[0][0]) for hwnd, rows in self.native_windows().items()
                   if hwnd not in previous and len(rows) == 1 and Path(rows[0][1]) == target]
            if len(new) == 1 and single_tab(new[0][0]):
                hwnd, identity = new[0]
                marker = "WindowsOperatorFolder:" + token_hex(16)
                self.windows.mark(hwnd, marker)
                self.owned[alias] = hwnd, identity, marker, target, revision
                self.current(alias, revision)
                return
            time.sleep(0.15)
        raise ValueError("new_single_tab_explorer_window_unverified")

    def navigate(self, alias, revision, target, check):
        window, owned = self.current(alias, revision)
        check()
        window.Navigate2(str(target))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            check()
            try:
                self.current(alias, revision, expected=target)
            except ValueError as error:
                if str(error) != "explorer_location_changed":
                    raise
            else:
                self.owned[alias] = *owned[:3], target, revision
                return
            time.sleep(0.15)
        raise ValueError("explorer_destination_unverified")

    def execute(self, alias, operation, binding, path):
        scope = "open" if operation == "open_document" else "explore"

        def action(root, grant, check):
            def live():
                check()
                if self.app_active():
                    raise ValueError("application_session_busy")
                self.windows.desktop()

            if not ordinary_operator_token():
                raise ValueError("standard_interactive_windows_token_required")
            with self.lock, apartment():
                revision = grant["revision"]
                live()
                if operation == "open_document":
                    _, owned = self.current(alias, revision)
                    selected = data_path(root, path, TEXT_TYPES)
                    if selected.parent != owned[3]:
                        raise ValueError("document_must_be_in_current_folder")
                    notepad = self.shell.parent / "System32" / "notepad.exe"
                    with pin_directory(selected.parent), pin_file(selected, limit=MAX_TEXT_BYTES) as (stream, _):
                        contents = checked_text(stream.read(MAX_TEXT_BYTES + 1).decode("utf-8"))
                        live()
                        self.current(alias, revision)
                        draft = Path(mkdtemp(prefix="document-preview-", dir=self.workspace)) / "Folder Preview.txt"
                        with draft.open("xb") as output:
                            output.write(contents)
                        if draft.read_bytes() != contents:
                            raise OSError("Document preview verification failed")
                        live()
                        subprocess.Popen([notepad, draft], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"path": path, "open_requested": True, "source_unchanged": True}
                if operation == "close":
                    _, owned = self.current(alias, revision)
                    live()
                    win32gui.PostMessage(owned[0], 0x0010, 0, 0)
                    deadline = time.monotonic() + 3
                    while win32gui.IsWindow(owned[0]) and time.monotonic() < deadline:
                        time.sleep(0.05)
                    if win32gui.IsWindow(owned[0]):
                        raise ValueError("explorer_close_unverified")
                    self.owned.pop(alias)
                    return {"closed": True}
                if operation == "inspect":
                    _, owned = self.current(alias, revision)
                    name = owned[3].relative_to(root).as_posix()
                    return listing(root, name, 0, live)
                target = relative(root, path, directory=True)
                with pin_directory(target):
                    if operation == "open":
                        self.launch(alias, revision, target, live)
                    else:
                        self.navigate(alias, revision, target, live)
                    live()
                    return {"path": path, "verified": True}

        return self.folders.run(alias, scope, "explorer_" + operation, binding, action)
