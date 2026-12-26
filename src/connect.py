"""Per-user permissions and opt-in regular ChatGPT private connection."""

import argparse
from contextlib import ExitStack, closing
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
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from urllib.request import ProxyHandler, build_opener
import webbrowser

import pywintypes
import win32api
import win32cred
import win32job

from catalog import InstalledApplicationCatalog, app_fingerprint
from control_state import ControlState
from folder_setup import folder_permissions
from local_pairing import LocalPairing, TUNNEL, listener_port
from settings import ATTENDED_SCOPES, SCOPES, app_root, authorised, exclusive, identity_matches, load, save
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


def tunnel_state(url_file):
    try:
        url = url_file.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", url):
            return "waiting"
        with LOOPBACK.open(url + "/readyz", timeout=1) as response:
            if response.status != 200:
                return "waiting"
        with LOOPBACK.open(url + "/health/control-plane", timeout=1) as response:
            observation = json.loads(response.read(8192))
        if observation.get("schema_version") == 1:
            details = observation.get("details", {})
            if observation.get("status") == "degraded" and details.get("http_status") in {401, 403}:
                return "rejected"
            if observation.get("status") == "ok" and details.get("last_success"):
                return "ready"
    except (OSError, ValueError, AttributeError):
        pass
    return "waiting"


def job_child(stack, job, command, options):
    child = subprocess.Popen(command, **options)

    def close():
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=5)

    stack.callback(close)
    handle = win32api.OpenProcess(0x0100 | 0x0001, False, child.pid)
    try:
        win32job.AssignProcessToJobObject(job, handle)
    finally:
        handle.Close()
    return child


def run_tunnel(root, connection, stopped, status, *, paired=False, arm=False):
    try:
        executable = Path(connection["executable"])
        with ExitStack() as stack:
            stack.enter_context(exclusive(root / "tunnel.lock"))
            tmp = stack.enter_context(tempfile.TemporaryDirectory(prefix="operator-private-connection-"))
            if not approved_executable(executable):
                raise RuntimeError("Verified companion required")
            health = Path(tmp) / "health.url"
            local_env = {name: value for name, value in os.environ.items() if name.upper() in SYSTEM_ENV}
            options = dict(cwd=tmp, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            job = win32job.CreateJobObject(None, "")
            stack.callback(job.Close)
            info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
            info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
            local = None
            if paired:
                profile = Path(tmp) / "pairing.json"
                port = listener_port(ControlState(root))
                bound = Path(tmp) / "pairing-bound"
                save(profile, {"tunnel": connection["id"], "arm": arm})
                local = job_child(stack, job, [sys.executable, "-E", "-s", "-B", HERE / "server.py",
                                               "--settings", root / "settings.json", "--pairing-profile",
                                               profile, "--port", str(port), "--bound-file", bound],
                                  {**options, "env": local_env})
                deadline = time.monotonic() + 8
                while not bound.is_file():
                    if local.poll() is not None or time.monotonic() >= deadline or stopped.wait(0.1):
                        raise RuntimeError("Paired worker did not bind its loopback port")
                upstream = {"MCP_SERVER_URL": f"http://127.0.0.1:{port}/mcp",
                            "MCP_STARTUP_WAIT_TIMEOUT": "5s", "HARPOON_ALLOW_PLAINTEXT_HTTP": "true"}
            else:
                command = (f'"{Path(sys.executable).as_posix()}" -E -s -B "{(HERE / "server.py").as_posix()}" '
                           f'--settings "{(root / "settings.json").as_posix()}"')
                upstream = {"MCP_COMMAND": command, "MCP_STDIO_FAILURE_POLICY": "exit"}
            environment = {**local_env, **upstream, "CONTROL_PLANE_API_KEY": connection["key"],
                           "CONTROL_PLANE_TUNNEL_ID": connection["id"], "HEALTH_LISTEN_ADDR": "127.0.0.1:0",
                           "HEALTH_URL_FILE": str(health)}
            options["env"] = environment
            preflight = subprocess.run([executable, "doctor"], **options, timeout=15)
            if preflight.returncode or stopped.is_set() or (local and local.poll() is not None):
                raise RuntimeError("Tunnel preflight needs attention")
            tunnel = job_child(stack, job, [executable, "run"], options)
            environment.clear()
            while tunnel.poll() is None and (local is None or local.poll() is None) and not stopped.wait(0.4):
                state = tunnel_state(health)
                if state == "ready":
                    status[0] = ("Ready for one local ChatGPT pairing." if arm else "Private connection ready.")
                elif state == "rejected":
                    status[0] = "OpenAI rejected the tunnel credential. Verify the runtime key and tunnel access."
                else:
                    status[0] = "Waiting for the private connection."
        status[0] = "Private connection stopped."
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError, pywintypes.error):
        status[0] = "Connection unavailable. Verify the official client, private tunnel, key and workspace."


def current_pairing(control):
    with closing(control.connect()) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='owner_pair'").fetchone():
            return None
        row = db.execute("SELECT resource FROM owner_pair WHERE id = 1").fetchone()
    if row is None:
        return None
    tunnel = row[0].removeprefix("https://api.openai.com/v1/mcp/")
    return LocalPairing(control, tunnel) if TUNNEL.fullmatch(tunnel) else None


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

    flags = {scope: tk.BooleanVar() for scope in SCOPES + ATTENDED_SCOPES}
    enabled = tk.BooleanVar()
    options = ttk.Frame(listing)
    options.pack(fill="x", pady=5)
    local_checks = [ttk.Checkbutton(options, text="Allow selected app", variable=enabled)]
    for name in SCOPES:
        local_checks.append(ttk.Checkbutton(options, text={"pointer": "Mouse"}.get(name, name.title()), variable=flags[name]))
    for check in local_checks:
        check.pack(side="left")

    attended = ttk.Frame(listing)
    attended.pack(fill="x", pady=(0, 5))
    ttk.Label(attended, text="Attended only").pack(side="left", padx=(0, 8))
    for name, label in (("read_text", "Read focused text"), ("dialogs", "Owned dialogs")):
        check = ttk.Checkbutton(attended, text=label, variable=flags[name])
        check.pack(side="left")
        local_checks.append(check)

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
        for key in flags:
            flags[key].set(bool(grant and grant.get(key)))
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
                chosen = {scope: flag.get() for scope, flag in flags.items() if scope in SCOPES or flag.get()}
                if not chosen["vision"] and (chosen["pointer"] or any(key in chosen for key in ATTENDED_SCOPES)):
                    messagebox.showinfo("Permissions", "Mouse, text readback and dialogs require window vision.", parent=ui)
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

    def trust_selected():
        ref = choice()
        if not ref or ref not in catalog:
            return
        try:
            grant = authorised(load(settings_path), catalog).get(ref)
            pair = current_pairing(standing.control)
            binding = pair.binding if pair else None
            if not binding or not identity_matches(catalog[ref], grant):
                messagebox.showinfo("Trusted app", "Pair ChatGPT and save this app's permissions first.", parent=ui)
                return
            scopes = ", ".join({"pointer": "mouse"}.get(key, key) for key in SCOPES if grant[key])
            days = simpledialog.askinteger("Trust application",
                                           f"Allow paired ChatGPT to use {catalog[ref]['Name']} ({scopes}) without "
                                           "another Windows prompt. For how many days?", initialvalue=7,
                                           minvalue=1, maxvalue=30, parent=ui)
            if days is not None:
                standing.issue(ref, grant, binding, days)
                state.set("Standing access saved for the paired connection.")
        except (OSError, ValueError, sqlite3.Error, pywintypes.error):
            messagebox.showerror("Trusted app", "Standing access could not be saved.", parent=ui)

    def revoke_selected():
        ref = choice()
        if ref is None:
            return
        try:
            standing.revoke(ref)
            state.set("Standing access revoked for this app.")
        except sqlite3.Error:
            messagebox.showerror("Trusted app", "Standing access could not be revoked.", parent=ui)

    trust = ttk.Frame(listing)
    trust.pack(fill="x")
    ttk.Button(trust, text="Trust selected app", command=trust_selected).pack(side="left")
    ttk.Button(trust, text="Revoke app trust", command=revoke_selected).pack(side="left", padx=5)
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
    ui.minsize(685, 775)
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

    def start(arm=False):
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
            known = current_pairing(control)
            paired = arm or bool(known and known.tunnel_resource.endswith("/" + connection["id"]))
            if paired and not TUNNEL.fullmatch(connection["id"]):
                raise ValueError("Dedicated tunnel ID required for pairing")
            if remember.get():
                save_connection(root, connection)
            api_key.set("")
            identity.set("")
        except (OSError, ValueError, sqlite3.Error, pywintypes.error):
            messagebox.showerror("Connection details", "Choose the pinned client and enter a valid test tunnel and runtime key.", parent=ui)
            return
        stopped.clear()
        status[0] = "Starting the private connection…"
        worker = threading.Thread(target=run_tunnel, args=(root, connection, stopped, status),
                                  kwargs={"paired": paired, "arm": arm})
        worker.start()

    remember = tk.BooleanVar(value=False)
    ttk.Checkbutton(panel, text="Save connection in Windows Credential Manager", variable=remember).pack(anchor="w")
    actions = ttk.Frame(panel)
    actions.pack(fill="x", pady=5)
    ttk.Button(actions, text="Get official client", command=lambda: webbrowser.open(RELEASE)).pack(side="left")
    ttk.Button(actions, text="Start private connection", command=start).pack(side="left", padx=4)
    ttk.Button(actions, text="Pair ChatGPT", command=lambda: start(True)).pack(side="left")
    ttk.Button(actions, text="Disconnect", command=stopped.set).pack(side="left", padx=4)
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

    def folder_binding():
        pairing = current_pairing(control)
        return pairing.binding if pairing else None

    ttk.Button(lower, text="Folder permissions…",
               command=lambda: folder_permissions(ui, control, folder_binding)).pack(side="left", padx=4)
    ttk.Label(panel, text="Codex uses the local stdio entry. See the separate Codex guide for setup.", wraplength=490).pack(anchor="w")

    def forget():
        stopped.set()
        try:
            pairing = current_pairing(control)
            if pairing:
                pairing.revoke()
            clear_connection(root)
        except (OSError, sqlite3.Error, pywintypes.error):
            messagebox.showerror("Forget connection", "The local connection could not be removed.", parent=ui)
            return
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
