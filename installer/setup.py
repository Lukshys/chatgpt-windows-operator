"""Guided per-user install with verified dependencies and transactional activation."""

import argparse
from contextlib import ExitStack
import ctypes
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import stat
import subprocess
import sys
import venv


BUNDLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUNDLE / "src"))
from control_state import ControlState, DATABASE_FILES
from settings import ATTENDED_SCOPES, app_root, exclusive, load, save


MARKER = "Lukshys.WindowsOperator/1\n"
ID = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:rc[0-9]+)?-[0-9a-f]{12}$")
OWNED = {".operator-installed", "versions", "current.json", "settings.json", "launch.py", "Settings.cmd",
         "setup.lock", "server.lock", "tunnel.lock", *DATABASE_FILES}


def is_reparse(path):
    return path.exists() and bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def check_environment():
    if os.name != "nt" or sys.getwindowsversion().build < 26100 or platform.machine().upper() != "AMD64":
        raise RuntimeError("Windows 11 x64 build 26100 or later is required.")
    if sys.version_info[:2] != (3, 15) or sys.maxsize <= 2**32:
        raise RuntimeError("Install 64-bit Python 3.15 with Tk support before running Setup.")
    if ctypes.windll.shell32.IsUserAnAdmin():
        raise RuntimeError("Run the installer normally from your Windows account without elevation.")


def check_root(root, *, create=False):
    if any(is_reparse(path) for path in (root, *root.parents)):
        raise RuntimeError("Setup requires a product folder without links or junctions.")
    marker = root / ".operator-installed"
    if not marker.exists() and create:
        root.mkdir(parents=True, exist_ok=True)
        if any(root.iterdir()):
            raise RuntimeError("Setup found files in a folder it does not own.")
        with marker.open("x", encoding="ascii", newline="\n") as stream:
            stream.write(MARKER)
    if is_reparse(marker) or not marker.is_file() or marker.read_text(encoding="ascii") != MARKER:
        raise RuntimeError("No Windows Operator installation was found here.")
    if set(p.name for p in root.iterdir()) - OWNED:
        raise RuntimeError("Setup found unrecognised files in the product directory.")
    if any(is_reparse(p) for p in root.iterdir()):
        raise RuntimeError("Setup found a linked product file.")


def pointers(root):
    try:
        data = json.loads((root / "current.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"active": None, "previous": None}
    if (not isinstance(data, dict) or set(data) != {"active", "previous"}
            or any(value is not None and (not isinstance(value, str) or not ID.fullmatch(value))
                   for value in data.values())):
        raise RuntimeError("The installed version record is invalid.")
    return data


def mutexes(stack, root):
    for name in ("setup.lock", "tunnel.lock", "server.lock"):
        stack.enter_context(exclusive(root / name))


def remove_version(folder):
    if not folder.exists():
        return
    if (not ID.fullmatch(folder.name) or is_reparse(folder)
            or any(child.is_symlink() or is_reparse(child) for child in folder.rglob("*"))):
        raise RuntimeError("Setup stopped before removing unexpected version files.")
    shutil.rmtree(folder)


def install(root, wheelhouse=None):
    check_root(root, create=True)
    with ExitStack() as stack:
        mutexes(stack, root)
        existing = pointers(root)
        if (root / "settings.json").exists():
            load(root / "settings.json")
        version = (BUNDLE / "VERSION").read_text(encoding="ascii").strip()
        version_id = f"{version}-{secrets.token_hex(6)}"
        if not ID.fullmatch(version_id):
            raise RuntimeError("Invalid bundle version.")
        target = root / "versions" / version_id
        target.mkdir(parents=True)
        try:
            shutil.copytree(BUNDLE / "src", target / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            shutil.copyfile(BUNDLE / "VERSION", target / "VERSION")
            venv.EnvBuilder(with_pip=True, symlinks=False).create(target / "environment")
            python = target / "environment" / "Scripts" / "python.exe"
            source = ["--no-index", "--find-links", str(wheelhouse)] if wheelhouse else ["--index-url", "https://pypi.org/simple"]
            subprocess.run([python, "-I", "-m", "pip", "--isolated", "install", "--disable-pip-version-check",
                            "--require-hashes", "--only-binary=:all:", *source,
                            "-r", str(BUNDLE / "requirements.lock")], check=True)
            subprocess.run([python, "-I", "-m", "pip", "--isolated", "check"], check=True)
            subprocess.run([python, "-E", "-s", "-B", target / "src" / "diagnose.py", "--smoke"], check=True)
            shutil.copyfile(BUNDLE / "installer" / "launch.py", root / "launch.py")
            (root / "Settings.cmd").write_text('@echo off\npy -3.15 -E -s -B "%~dp0launch.py" settings\n', encoding="ascii")
            if not (root / "settings.json").exists():
                save(root / "settings.json", load(root / "settings.json"))
            save(root / "current.json", {"active": version_id, "previous": existing["active"]})
        except BaseException:
            remove_version(target)
            raise
        previous = existing["previous"]
        if previous and previous != existing["active"]:
            remove_version(root / "versions" / previous)


def rollback(root):
    check_root(root)
    with ExitStack() as stack:
        mutexes(stack, root)
        current = pointers(root)
        candidate = current["previous"]
        if not candidate:
            raise RuntimeError("There is no verified previous installation to restore.")
        previous = root / "versions" / candidate
        if not (previous / "environment" / "Scripts" / "python.exe").is_file():
            raise RuntimeError("There is no verified previous installation to restore.")
        if ((root / DATABASE_FILES[0]).exists() and not (previous / "src" / "control_state.py").is_file()
                and ControlState(root).read()[1]):
            raise RuntimeError("Restore control in local Settings before rolling back to a version without emergency stop.")
        settings_path = root / "settings.json"
        if settings_path.exists():
            settings = load(settings_path)
            target = (previous / "VERSION").read_text().strip()
            if target == "0.1.0rc1" and settings["version"] != 1:
                # The old runtime cannot interpret catalog-bound identities.
                save(settings_path, {"version": 1, "lease_seconds": settings["lease_seconds"], "apps": {}})
            elif target in {"0.1.0rc2", "0.1.0rc3", "0.1.0rc4", "0.1.0rc5"}:
                # Older workers reject unknown keys. Never broaden a signed grant on rollback.
                apps = {ref: flags for ref, flags in settings["apps"].items()
                        if not any(scope in flags for scope in ATTENDED_SCOPES)}
                if apps != settings["apps"]:
                    save(settings_path, {**settings, "apps": apps})
        save(root / "current.json", {"active": candidate, "previous": current["active"]})


def uninstall(root, *, keep_settings):
    check_root(root)
    with ExitStack() as stack:
        mutexes(stack, root)
        loaded = pointers(root)
        active = loaded["active"]
        if not keep_settings and active:
            version = root / "versions" / active
            subprocess.run([version / "environment" / "Scripts" / "python.exe", "-E", "-s", "-B",
                            version / "src" / "connect.py", "--root", root, "--forget"], check=True)
        versions = root / "versions"
        if versions.exists():
            for folder in versions.iterdir():
                remove_version(folder)
            versions.rmdir()
        for name in ("current.json", "launch.py", "Settings.cmd"):
            (root / name).unlink(missing_ok=True)
        if not keep_settings:
            for name in ("settings.json", *DATABASE_FILES):
                (root / name).unlink(missing_ok=True)
    if not keep_settings:
        for name in ("setup.lock", "server.lock", "tunnel.lock", ".operator-installed"):
            (root / name).unlink(missing_ok=True)
        root.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("install", "repair", "rollback", "uninstall"))
    parser.add_argument("--root", type=Path, help="Use a separate product root for validation.")
    parser.add_argument("--wheelhouse", type=Path, help="Use a verified local collection of pinned wheels.")
    parser.add_argument("--keep-settings", action="store_true")
    args = parser.parse_args()
    check_environment()
    root = (args.root or app_root()).absolute()
    action = args.action
    if action is None:
        print("Windows Operator per-user Setup\n\n1. Install, update, or repair\n2. Roll back\n3. Uninstall\n4. Exit")
        action = {"1": "install", "2": "rollback", "3": "uninstall"}.get(input("Choose 1, 2, 3 or 4: ").strip())
        if action is None:
            return
        if action == "uninstall":
            if input("Remove this installation? [y/N]: ").strip().casefold() != "y":
                return
            args.keep_settings = input("Keep application settings and saved connection? [y/N]: ").strip().casefold() == "y"
    if action in {"install", "repair"}:
        install(root, args.wheelhouse)
        print("Installation verified. Open Settings.cmd in the product folder to enable an app or connect ChatGPT.")
        if not args.action:
            subprocess.Popen([sys.executable, "-E", "-s", "-B", root / "launch.py", "settings"])
    elif action == "rollback":
        rollback(root)
        print("Previous verified version selected. Restart your client before reconnecting.")
    else:
        uninstall(root, keep_settings=args.keep_settings)
        print("Windows Operator was removed. Remove its named entry from ChatGPT or Codex if you connected one.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Setup could not finish. {error}") from None
