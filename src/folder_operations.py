"""Folder-scoped file operations and the shared authorisation boundary."""

from contextlib import ExitStack
from hashlib import sha256
from itertools import islice
import os
from pathlib import Path
import re
import sqlite3
import stat
from tempfile import NamedTemporaryFile
import time

import pywintypes

from folder_grants import FolderGrants
from folder_paths import (ATTRS, MAX_TEXT_BYTES, TEXT_TYPES, TRANSFER_TYPES, component,
                          ordinary_file, pin_directory, pin_file, relative, rename_file)
from window_core import Rejected


class FolderOperations:
    def __init__(self, control, current_binding):
        self.grants = FolderGrants(control)
        self.current_binding = current_binding

    def owner(self, binding):
        if not binding or binding[1] <= time.time() or binding[0] != self.current_binding():
            raise Rejected("verified_owner_connection_required")
        return binding[0]

    def discover(self, binding):
        owner = self.owner(binding)
        folders = []
        for alias in self.grants.aliases():
            try:
                grant, _ = self.grants.get(alias, owner)
            except ValueError:
                continue
            folders.append({"folder": alias, "permissions": grant["scopes"]})
        return {"folders": folders}

    def run(self, alias, capability, operation, binding, action):
        owner = self.owner(binding)
        try:
            grant, state = self.grants.get(alias, owner, capability=capability)
            root = self.grants.root(grant)

            def check():
                self.owner(binding)
                if self.grants.get(alias, owner, capability=capability) != (grant, state):
                    raise ValueError("folder_authorisation_changed")

            with pin_directory(root) as identity:
                if list(identity) != grant["identity"]:
                    raise ValueError("folder_identity_changed")
                check()
                receipt = self.grants.receipt(alias, operation)
                try:
                    outcome = action(root, grant, check)
                except Exception:
                    self.grants.complete(receipt, "needs_verification")
                    raise
                self.grants.complete(receipt, outcome.get("outcome", "verified"))
                return {**outcome, "receipt": receipt}
        except ValueError as error:
            raise Rejected(str(error)) from None
        except (OSError, pywintypes.error, pywintypes.com_error, sqlite3.Error):
            raise Rejected("folder_operation_unavailable") from None

    def execute(self, alias, operation, binding, path, destination, expected, text, backup_id, offset):
        methods = {
            "list": ("browse", lambda root, grant, check: listing(root, path, offset, check)),
            "read": ("read", lambda root, grant, check: read_text(root, path, check)),
            "file_info": ("browse", lambda root, grant, check: file_info(root, path, check)),
            "mkdir": ("create", lambda root, grant, check: mkdir(root, path, check)),
            "create": ("create", lambda root, grant, check: create(root, path, text, check)),
            "edit": ("edit", lambda root, grant, check: edit(root, path, expected, checked_text(text),
                        lambda old: self.grants.save_backup(grant, path, old), check)),
            "restore": ("edit", lambda root, grant, check: edit(root, path, expected,
                           self.grants.load_backup(grant, path, backup_id),
                           lambda old: self.grants.save_backup(grant, path, old), check)),
            "copy": ("copy", lambda root, grant, check: transfer(root, path, destination, expected, False, check)),
            "move": ("move", lambda root, grant, check: transfer(root, path, destination, expected, True, check)),
        }
        scope, method = methods[operation]
        return self.run(alias, scope, operation, binding, method)


def data_path(root, name, kinds):
    path = relative(root, name)
    if path.suffix.casefold() not in kinds or path.name.startswith(".operator-"):
        raise ValueError("unsupported_file_type")
    return path


def listing(root, name, offset, check):
    path = relative(root, name, directory=True)
    with pin_directory(path), os.scandir(path) as entries:
        page = []
        clipped = False
        for index, item in enumerate(islice(entries, 2001)):
            if index == 2000:
                clipped = True
                break
            if not component(item.name) or item.name.startswith(".operator-"):
                continue
            info = os.lstat(item.path)
            if info.st_file_attributes & ATTRS:
                continue
            if stat.S_ISDIR(info.st_mode):
                page.append({"name": item.name, "kind": "folder"})
            elif ordinary_file(info) and Path(item.name).suffix.casefold() in TRANSFER_TYPES:
                page.append({"name": item.name, "kind": "file", "bytes": info.st_size})
        check()
        page.sort(key=lambda item: (item["kind"] != "folder", item["name"].casefold()))
        return {"path": name, "entries": page[offset:offset + 60],
                "next_offset": offset + 60 if offset + 60 < len(page) else None, "scan_limit_reached": clipped}


def checked_text(text):
    data = text.encode("utf-8")
    if len(data) > MAX_TEXT_BYTES or b"\0" in data:
        raise ValueError("use_bounded_utf8_text")
    return data


def checked_digest(stream, expected, check):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("include_verified_sha256")
    current = hash_stream(stream, check)
    if current != expected:
        raise ValueError("file_contents_changed")
    return current


def hash_stream(stream, check):
    digest = sha256()
    for piece in iter(lambda: stream.read(1024 * 1024), b""):
        check()
        digest.update(piece)
    return digest.hexdigest()


def read_text(root, name, check):
    path = data_path(root, name, TEXT_TYPES)
    with pin_directory(path.parent), pin_file(path, limit=MAX_TEXT_BYTES) as (stream, _):
        data = stream.read(MAX_TEXT_BYTES + 1)
        text = data.decode("utf-8")
        checked_text(text)
        check()
    return {"path": name, "text": text, "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def file_info(root, name, check):
    path = data_path(root, name, TRANSFER_TYPES)
    with pin_directory(path.parent), pin_file(path) as (stream, info):
        digest = hash_stream(stream, check)
        check()
    return {"path": name, "sha256": digest, "bytes": info.st_size}


def mkdir(root, name, check):
    path = relative(root, name)
    if path.name.startswith(".operator-"):
        raise ValueError("protected_folder")
    with pin_directory(path.parent):
        check()
        path.mkdir()
        with pin_directory(path):
            return {"path": name, "created": True}


def add_file(path, chunks, expected, check):
    temporary = None
    original = None
    committed = False
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".operator-", delete=False) as output:
            temporary = Path(output.name)
            original = os.fstat(output.fileno())
            for chunk in chunks:
                check()
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        with pin_file(temporary, moving=True) as (stream, info):
            if not os.path.samestat(info, original) or checked_digest(stream, expected, check) != expected:
                raise ValueError("new_file_verification_failed")
            check()
            rename_file(stream, path)
            committed = True
            if not os.path.samestat(info, path.lstat()):
                raise OSError("Published file identity changed")
        return {"sha256": expected, "bytes": info.st_size}
    finally:
        if temporary is not None and original and not committed:
            try:
                same_file = os.path.samestat(original, temporary.lstat())
            except FileNotFoundError:
                same_file = False
            if same_file:
                temporary.unlink(missing_ok=True)


def create(root, name, text, check):
    path = data_path(root, name, TEXT_TYPES)
    data = checked_text(text)
    with pin_directory(path.parent):
        return {"path": name, **add_file(path, (data,), sha256(data).hexdigest(), check)}


def edit(root, name, expected, data, save_old, check):
    path = data_path(root, name, TEXT_TYPES)
    checked_text(data.decode("utf-8"))
    with pin_directory(path.parent), pin_file(path, writing=True, limit=MAX_TEXT_BYTES) as (stream, _):
        checked_digest(stream, expected, check)
        stream.seek(0)
        original = stream.read(MAX_TEXT_BYTES + 1)
        checked_text(original.decode("utf-8"))
        backup_id = save_old(original)

        def store(content):
            stream.seek(0)
            stream.write(content)
            stream.truncate()
            stream.flush()
            os.fsync(stream.fileno())
            stream.seek(0)
            if stream.read(MAX_TEXT_BYTES + 1) != content:
                raise OSError("Write verification failed")

        check()
        try:
            store(data)
        except OSError:
            try:
                store(original)
            except OSError:
                return {"outcome": "recover_from_backup", "backup_id": backup_id}
            return {"outcome": "original_restored", "backup_id": backup_id}
        return {"path": name, "sha256": sha256(data).hexdigest(), "bytes": len(data), "backup_id": backup_id}


def transfer(root, name, destination, expected, moving, check):
    source = data_path(root, name, TRANSFER_TYPES)
    target = data_path(root, destination, TRANSFER_TYPES)
    if source == target or source.suffix.casefold() != target.suffix.casefold():
        raise ValueError("choose_a_new_name_with_the_same_extension")
    with ExitStack() as stack:
        stack.enter_context(pin_directory(source.parent))
        stack.enter_context(pin_directory(target.parent))
        stream, info = stack.enter_context(pin_file(source, moving=moving))
        checked_digest(stream, expected, check)
        check()
        if moving:
            rename_file(stream, target)
            if not os.path.samestat(info, target.lstat()) or source.exists():
                raise OSError("Move verification failed")
            result = {"sha256": expected, "bytes": info.st_size}
        else:
            stream.seek(0)
            result = add_file(target, iter(lambda: stream.read(1024 * 1024), b""), expected, check)
    return {"destination": destination, **result}
