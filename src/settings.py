"""Local settings. Connection credentials are handled by the launcher."""

from contextlib import contextmanager
import json
import msvcrt
import os
from pathlib import Path
import tempfile


APP_NAMES = {"calculator": "Calculator", "notepad": "Notepad"}
SCOPES = ("vision", "pointer", "keyboard")
DEFAULT = {"version": 1, "lease_seconds": 180, "apps": {}}


def app_root():
    return Path(os.environ["LOCALAPPDATA"]) / "Lukshys" / "WindowsOperator"


@contextmanager
def exclusive(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("Another setup or Operator session is using this profile.") from exc
        try:
            yield
        finally:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)


def load(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(8193)
    except FileNotFoundError:
        return {**DEFAULT, "apps": {}}
    if len(raw) > 8192:
        raise ValueError("Settings exceed the size limit")
    settings = json.loads(raw)
    if (not isinstance(settings, dict) or set(settings) != set(DEFAULT) or type(settings["version"]) is not int
            or settings["version"] != 1 or type(settings["lease_seconds"]) is not int
            or not 60 <= settings["lease_seconds"] <= 240 or not isinstance(settings["apps"], dict)):
        raise ValueError("Invalid Windows Operator settings")
    for app, flags in settings["apps"].items():
        if (app not in APP_NAMES or not isinstance(flags, dict) or set(flags) != set(SCOPES)
                or any(type(v) is not bool for v in flags.values()) or (flags["pointer"] and not flags["vision"])):
            raise ValueError("Invalid application permission settings")
    return settings


def save(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix="settings-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(settings, stream, indent=2)
            stream.write("\n")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
