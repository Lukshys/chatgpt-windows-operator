"""Local settings. Connection credentials are handled by the launcher."""

from contextlib import contextmanager
import json
import msvcrt
import os
from pathlib import Path
import re
import tempfile

from catalog import LEGACY_FAMILIES, app_fingerprint, legacy_ref

SCOPES = ("vision", "pointer", "keyboard")
ATTENDED_SCOPES = ("read_text", "dialogs")
DEFAULT = {"version": 2, "lease_seconds": 180, "apps": {}}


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


def valid_app_grant(flags):
    required = {*SCOPES, "identity"}
    return (isinstance(flags, dict) and required <= flags.keys() <= required | set(ATTENDED_SCOPES)
            and isinstance(flags["identity"], str) and bool(re.fullmatch(r"[0-9a-f]{64}", flags["identity"]))
            and all(type(flags[scope]) is bool for scope in SCOPES)
            and all(flags[scope] is True for scope in ATTENDED_SCOPES if scope in flags)
            and (flags["vision"] or not (flags["pointer"] or any(scope in flags for scope in ATTENDED_SCOPES))))


def load(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(262145)
    except FileNotFoundError:
        return {**DEFAULT, "apps": {}}
    if len(raw) > 262144:
        raise ValueError("Settings exceed the size limit")
    settings = json.loads(raw)
    if (not isinstance(settings, dict) or set(settings) != set(DEFAULT) or type(settings["version"]) is not int
            or settings["version"] not in {1, 2} or type(settings["lease_seconds"]) is not int
            or not 60 <= settings["lease_seconds"] <= 240 or not isinstance(settings["apps"], dict)):
        raise ValueError("Invalid Windows Operator settings")
    for app, flags in settings["apps"].items():
        if not isinstance(flags, dict):
            raise ValueError("Invalid application permission settings")
        if settings["version"] == 1:
            valid = (app in LEGACY_FAMILIES and set(flags) == set(SCOPES)
                     and all(type(flags[scope]) is bool for scope in SCOPES)
                     and (flags["vision"] or not flags["pointer"]))
        else:
            valid = bool(re.fullmatch(r"[0-9a-f]{32}", app)) and valid_app_grant(flags)
        if not valid:
            raise ValueError("Invalid application permission settings")
    return settings


def authorised(settings, catalog):
    if settings["version"] == 2:
        return settings["apps"].copy()
    # Old setup could grant only exact packaged identities. Never translate a
    # legacy name to an executable or to an ambiguous package registration.
    return {ref: {**flags, "identity": app_fingerprint(catalog[ref])}
            for alias, flags in settings["apps"].items() if (ref := legacy_ref(catalog, alias))}


def identity_matches(row, grant):
    try:
        return row is not None and grant is not None and app_fingerprint(row) == grant["identity"]
    except (OSError, ValueError):
        return False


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
