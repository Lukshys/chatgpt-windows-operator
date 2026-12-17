"""Per-user permissions and opt-in regular ChatGPT private connection."""

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.request import ProxyHandler, build_opener
import webbrowser

import pywintypes
import win32api
import win32cred
import win32job

from catalog import InstalledApplicationCatalog, app_fingerprint
from control_state import ControlState
from settings import SCOPES, app_root, authorised, exclusive, identity_matches, load, save
from standing_grants import StandingGrants


RELEASE = "https://github.com/openai/tunnel-client/releases/tag/v0.0.21"
CLIENT_HASH = "e0b2f25d08f24a4ddb7a04f3d43b62f88d4b18a5b20f2e478295cd8f353f21e5"
SYSTEM_ENV = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "PATH", "TEMP", "TMP",
              "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROCESSOR_ARCHITECTURE"}
LOOPBACK = build_opener(ProxyHandler({}))
HERE = Path(__file__).resolve().parent


def credential_target(root):
    suffix = sha256(os.path.normcase(os.fspath(root.resolve())).encode()).hexdigest()[:24]
    return f"Lukshys.WindowsOperator.ChatGPT.{suffix}"


def load_connection(root):
    try:
        record = win32cred.CredRead(credential_target(root), win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        if error.winerror == 1168:
            return None
        raise
    return json.loads(bytes(record["CredentialBlob"]).decode("utf-16-le").rstrip("\x00"))


def save_connection(root, connection):
    blob = json.dumps(connection)
    if len(blob.encode("utf-16-le")) > 2560:
        raise ValueError("Connection details exceed Credential Manager limits")
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": credential_target(root),
                        "CredentialBlob": blob,
                        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE, "UserName": "Windows Operator"}, 0)


def clear_connection(root):
    try:
        win32cred.CredDelete(credential_target(root), win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        if error.winerror != 1168:
            raise


def approved_executable(path):
    if not path.is_absolute() or path.name.casefold() != "tunnel-client.exe":
        return False
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest() == CLIENT_HASH


def ready(url_file):
    try:
        url = url_file.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", url):
            return False
        with LOOPBACK.open(url + "/readyz", timeout=1) as response:
            return response.status == 200
    except (OSError, ValueError):
        return False


def run_tunnel(root, connection, stopped, status):
    try:
        executable = Path(connection["executable"])
        with exclusive(root / "tunnel.lock"), tempfile.TemporaryDirectory(prefix="operator-private-connection-") as tmp:
            if not approved_executable(executable):
                raise RuntimeError("Verified companion required")
            health = Path(tmp) / "health.url"
            environment = {name: value for name, value in os.environ.items() if name.upper() in SYSTEM_ENV}
            command = (f'"{Path(sys.executable).as_posix()}" -E -s -B "{(HERE / "server.py").as_posix()}" '
                       f'--settings "{(root / "settings.json").as_posix()}"')
            environment.update(CONTROL_PLANE_API_KEY=connection["key"], CONTROL_PLANE_TUNNEL_ID=connection["id"],
                               MCP_COMMAND=command, MCP_STDIO_FAILURE_POLICY="exit", HEALTH_LISTEN_ADDR="127.0.0.1:0",
                               HEALTH_URL_FILE=str(health))
            options = dict(env=environment, cwd=tmp, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            preflight = subprocess.run([executable, "doctor"], **options, timeout=15)
            if preflight.returncode or stopped.is_set():
                raise RuntimeError("Tunnel preflight needs attention")
            job = win32job.CreateJobObject(None, "")
            try:
                info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
                info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
                child = subprocess.Popen([executable, "run"], **options)
                environment.clear()
                try:
                    access = 0x0100 | 0x0001
                    handle = win32api.OpenProcess(access, False, child.pid)
                    try:
                        win32job.AssignProcessToJobObject(job, handle)
                    finally:
                        handle.Close()
                    while child.poll() is None and not stopped.wait(0.4):
                        status[0] = ("Private runtime ready. Finish connection in ChatGPT Plugins." if ready(health) else
                                     "Waiting for the private runtime. Check your key and workspace if this persists.")
                finally:
                    if child.poll() is None:
                        win32job.TerminateJobObject(job, 0)
                        if child.poll() is None:
                            child.terminate()
                    child.wait(timeout=5)
            finally:
                job.Close()
            status[0] = "Private connection stopped."
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError, pywintypes.error):
        status[0] = "Connection unavailable. Verify the official client, private tunnel, key and workspace."


def app_permissions(ui, panel, settings_path, discover, standing):
    listing = ttk.Frame(panel)
    listing.pack(fill="both", expand=True)
    controls = ttk.Frame(listing)
    controls.pack(fill="x", pady=(0, 4))
    search = tk.StringVar()
    ttk.Label(controls, text="Search installed apps").pack(side="left")
    ttk.Entry(controls, textvariable=search).pack(side="left", padx=5, fill="x", expand=True)
    grid = ttk.Frame(listing)
    grid.pack(fill="both", expand=True)
    tree = ttk.Treeview(grid, columns=("type", "permission"), show="tree headings", height=6, selectmode="browse")
    tree.heading("#0", text="Application")
    tree.heading("type", text="Type")
    tree.heading("permission", text="Local permission")
    tree.column("#0", width=260)
    tree.column("type", width=100, stretch=False)
    tree.column("permission", width=130, stretch=False)
    tree.pack(side="left", fill="both", expand=True)
    scroll = ttk.Scrollbar(grid, orient="vertical", command=tree.yview)
    scroll.pack(side="right", fill="y")
    tree.configure(yscrollcommand=scroll.set)
    state = tk.StringVar(value="Looking for installed applications…")
    identity_label = tk.StringVar(value="Select an app to review its permissions.")
    ttk.Label(listing, textvariable=state).pack(anchor="w", pady=(3, 0))
    ttk.Label(listing, textvariable=identity_label, wraplength=620).pack(anchor="w")

    flags = {scope: tk.BooleanVar() for scope in SCOPES}
    enabled = tk.BooleanVar()
    options = ttk.Frame(listing)
    options.pack(fill="x", pady=5)
    local_checks = [ttk.Checkbutton(options, text="Allow selected app", variable=enabled)]
    for name in SCOPES:
        local_checks.append(ttk.Checkbutton(options, text={"pointer": "Mouse"}.get(name, name.title()), variable=flags[name]))
    for check in local_checks:
        check.pack(side="left")

    catalog, grants = {}, {}
    changes = SimpleQueue()
    loading = False

    def choice():
        selection = tree.selection()
        return selection[0] if selection else None

    def selected(_event=None):
        ref = choice()
        row, grant = catalog.get(ref), grants.get(ref)
        for button in local_checks:
            button.configure(state="normal" if row and not loading else "disabled")
        allow.configure(state="normal" if ref and not loading else "disabled")
        current = bool(grant and row and identity_matches(row, grant))
        enabled.set(current)
        for key in SCOPES:
            flags[key].set(bool(grant and grant[key]))
        if row:
            identity_label.set(row.get("path", row["AppID"]))
        else:
            identity_label.set("You can remove this unavailable approval." if ref else "Select an app to review its permissions.")

    def render(*_args):
        previous = choice()
        for entry in tree.get_children():
            tree.delete(entry)
        phrase = search.get().strip().casefold()
        for ref in sorted(catalog.keys() | grants.keys(), key=lambda item: catalog.get(item, {}).get("Name", "Unavailable").casefold()):
            row, grant = catalog.get(ref), grants.get(ref)
            label = row["Name"] if row else "Unavailable app · " + ref[:8]
            if phrase and phrase not in label.casefold():
                continue
            kind = ("Packaged" if "family" in row else "Desktop") if row else "Unavailable"
            permission = "Off" if not grant else "Allowed" if identity_matches(row, grant) else "Review again"
            tree.insert("", "end", iid=ref, text=label, values=(kind, permission))
        if previous and tree.exists(previous):
            tree.selection_set(previous)
        selected()

    def refresh():
        nonlocal loading
        if loading:
            return
        loading = True
        state.set("Looking for installed applications…")
        selected()

        def scan():
            try:
                rows = discover()
                changes.put((rows, authorised(load(settings_path), rows)))
            except (OSError, ValueError, subprocess.SubprocessError):
                changes.put(None)

        threading.Thread(target=scan, daemon=True).start()

    def poll():
        nonlocal catalog, grants, loading
        try:
            result = changes.get_nowait()
        except Empty:
            pass
        else:
            loading = False
            if result is None:
                state.set("Windows could not refresh the application catalog. Try again.")
            else:
                catalog, grants = result
                state.set(f"{len(catalog)} compatible applications found. Refresh after installing an app.")
            render()
        ui.after(100, poll)

    def save_selected():
        nonlocal grants
        ref = choice()
        row = catalog.get(ref)
        if not ref or loading:
            return
        try:
            settings = load(settings_path)
            updated = authorised(settings, catalog)
            previous = updated.get(ref)
            if row and enabled.get():
                chosen = {scope: value.get() for scope, value in flags.items()}
                if chosen["pointer"] and not chosen["vision"]:
                    messagebox.showinfo("Permissions", "Mouse interaction requires window vision.", parent=ui)
                    return
                updated[ref] = {**chosen, "identity": app_fingerprint(row)}
            else:
                updated.pop(ref, None)
            if previous != updated.get(ref):
                standing.revoke(ref)
            save(settings_path, {**settings, "version": 2, "apps": updated})
            grants = updated
        except (OSError, ValueError, sqlite3.Error):
            messagebox.showerror("Permissions", "The app or settings changed. Refresh and try again.", parent=ui)
            return
        render()
        state.set("Permissions saved. Active sessions are revoked when permissions change.")

    allow = ttk.Button(options, text="Save app permissions", command=save_selected)
    allow.pack(side="left", padx=6)
    ttk.Button(controls, text="Refresh installed apps", command=refresh).pack(side="right")
    search.trace_add("write", render)
    tree.bind("<<TreeviewSelect>>", selected)
    selected()
    refresh()
    ui.after(100, poll)


def interface(root, discover=None):
    control = ControlState(root)
    ui = tk.Tk()
    ui.title("Windows Operator Setup")
    ui.minsize(640, 730)
    panel = ttk.Frame(ui, padding=16)
    panel.pack(fill="both", expand=True)
    settings_path = root / "settings.json"
    stopped = threading.Event()
    worker = None
    status = ["Private connection off."]
    label = tk.StringVar(value=status[0])

    ttk.Label(panel, text="Connect regular ChatGPT", font=("Segoe UI", 15, "bold")).pack(anchor="w")
    ttk.Label(panel, text="Start a private connection only when you want to use it.", wraplength=490).pack(anchor="w")
    connection_fields = ttk.Frame(panel, padding=(0, 8))
    connection_fields.pack(fill="x")
    path = tk.StringVar()
    identity = tk.StringVar()
    api_key = tk.StringVar()
    for row, (title, value) in enumerate((("Official client", path), ("Tunnel ID", identity), ("Runtime key", api_key))):
        ttk.Label(connection_fields, text=title).grid(row=row, column=0, sticky="w")
        ttk.Entry(connection_fields, textvariable=value, show="•" if row else "").grid(row=row, column=1, sticky="ew")
    connection_fields.columnconfigure(1, weight=1)

    def choose_client():
        result = filedialog.askopenfilename(title="Select verified OpenAI tunnel-client.exe", filetypes=[("Executable", "*.exe")])
        if result:
            path.set(result)

    ttk.Button(connection_fields, text="Browse", command=choose_client).grid(row=0, column=2)
    private = tk.BooleanVar(value=False)
    ttk.Checkbutton(panel, text="This connection is private and restricted to me.", variable=private).pack(anchor="w")

    def start():
        nonlocal worker
        if worker and worker.is_alive():
            return
        if not private.get():
            messagebox.showinfo("Private connection", "Confirm owner-only access before starting.", parent=ui)
            return
        try:
            old = load_connection(root) or {}
            connection = {"executable": path.get().strip() or old.get("executable", ""),
                          "id": identity.get().strip() or old.get("id", ""),
                          "key": api_key.get().strip() or old.get("key", "")}
            if (not re.fullmatch(r"tunnel_[A-Za-z0-9_-]{16,160}", connection["id"])
                    or not re.fullmatch(r"sk-[A-Za-z0-9_-]{20,500}", connection["key"])
                    or not approved_executable(Path(connection["executable"]))):
                raise ValueError("Connection details incomplete")
            if remember.get():
                save_connection(root, connection)
            api_key.set("")
            identity.set("")
        except (OSError, ValueError, pywintypes.error):
            messagebox.showerror("Connection details", "Choose the pinned client and enter a valid test tunnel and runtime key.", parent=ui)
            return
        stopped.clear()
        status[0] = "Starting the private connection…"
        worker = threading.Thread(target=run_tunnel, args=(root, connection, stopped, status))
        worker.start()

    remember = tk.BooleanVar(value=False)
    ttk.Checkbutton(panel, text="Save connection in Windows Credential Manager", variable=remember).pack(anchor="w")
    actions = ttk.Frame(panel)
    actions.pack(fill="x", pady=5)
    ttk.Button(actions, text="Get official client", command=lambda: webbrowser.open(RELEASE)).pack(side="left")
    ttk.Button(actions, text="Start private connection", command=start).pack(side="left", padx=4)
    ttk.Button(actions, text="Disconnect", command=stopped.set).pack(side="left")
    ttk.Button(actions, text="ChatGPT Plugins", command=lambda: webbrowser.open("https://chatgpt.com/plugins")).pack(side="right")
    ttk.Label(panel, textvariable=label, wraplength=490).pack(anchor="w")

    control_status = tk.StringVar()
    displayed_revision = None

    def emergency_stop():
        try:
            control.stop(source="setup")
        except RuntimeError:
            stopped.set()
            messagebox.showerror("Emergency stop", "The private connection is closing. "
                                 "The emergency stop could not be saved.", parent=ui)
        refresh_control()

    def restore_control():
        revision = displayed_revision
        if revision is None or not messagebox.askyesno(
                "Restore control", "Allow new application sessions again?", parent=ui):
            return
        try:
            if not control.reset(revision):
                messagebox.showinfo("Emergency stop", "The stop state changed. Review it before restoring control.", parent=ui)
        except RuntimeError:
            messagebox.showerror("Emergency stop", "Control could not be restored.", parent=ui)
        refresh_control()

    safety = ttk.Frame(panel)
    safety.pack(fill="x", pady=(6, 0))
    ttk.Button(safety, text="Emergency stop", command=emergency_stop).pack(side="left")
    restore = ttk.Button(safety, text="Restore control", command=restore_control)
    restore.pack(side="left", padx=4)
    ttk.Label(safety, textvariable=control_status).pack(side="left")

    def refresh_control():
        nonlocal displayed_revision
        try:
            revision, latched = control.read()
            displayed_revision = revision if latched else None
            control_status.set("Control stopped." if latched else "Emergency stop clear.")
        except RuntimeError:
            displayed_revision = None
            control_status.set("Emergency stop state unavailable.")
        restore.configure(state="normal" if displayed_revision is not None else "disabled")

    ttk.Separator(panel).pack(fill="x", pady=10)
    ttk.Label(panel, text="Local application permissions", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    app_permissions(ui, panel, settings_path, discover or InstalledApplicationCatalog().catalog,
                    StandingGrants(control))

    def check(calculator=False):
        if worker and worker.is_alive():
            messagebox.showinfo("Local diagnostics", "Stop the private connection before running a local test.", parent=ui)
            return
        arguments = ["--calculator-test", "--settings", settings_path] if calculator else ["--smoke"]
        subprocess.Popen([sys.executable, "-E", "-s", "-B", HERE / "diagnose.py", "--wait", *arguments],
                         shell=False, creationflags=subprocess.CREATE_NEW_CONSOLE)

    lower = ttk.Frame(panel)
    lower.pack(fill="x", pady=8)
    ttk.Button(lower, text="Check MCP", command=check).pack(side="left", padx=4)
    ttk.Button(lower, text="Test Calculator", command=lambda: check(True)).pack(side="left")
    ttk.Label(panel, text="Codex uses the local stdio entry. See the separate Codex guide for setup.", wraplength=490).pack(anchor="w")

    def forget():
        stopped.set()
        clear_connection(root)
        identity.set("")
        api_key.set("")
        path.set("")

    ttk.Button(panel, text="Forget saved connection", command=forget).pack(anchor="w", pady=4)

    def close():
        stopped.set()
        if worker and worker.is_alive():
            ui.after(150, close)
        else:
            ui.destroy()

    def refresh():
        label.set(status[0])
        refresh_control()
        ui.after(400, refresh)

    ui.protocol("WM_DELETE_WINDOW", close)
    refresh()
    ui.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=app_root())
    parser.add_argument("--forget", action="store_true")
    arguments = parser.parse_args()
    if arguments.forget:
        clear_connection(arguments.root)
    else:
        with exclusive(arguments.root / "setup.lock"):
            interface(arguments.root)
