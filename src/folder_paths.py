"""Open and pin ordinary Windows paths for folder-scoped operations."""

from contextlib import closing, contextmanager, ExitStack
from ctypes import WinDLL, WinError, Structure, addressof, create_string_buffer, memmove, sizeof
from ctypes import wintypes
import msvcrt
import os
from pathlib import Path
import re
import stat

import win32file


ATTRS = stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³])(?:\..*)?", re.I)
BLOCKED_ROOT_PARTS = {"windows", "program files", "program files (x86)", "programdata", "appdata",
                      "system volume information", "$recycle.bin"}
MAX_TEXT_BYTES = 48 * 1024
MAX_TRANSFER_BYTES = 64 * 1024 * 1024
TEXT_TYPES = {".txt", ".md", ".csv", ".json", ".toml"}
DOCUMENT_TYPES = TEXT_TYPES | {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx", ".xlsx", ".pptx"}
TRANSFER_TYPES = DOCUMENT_TYPES | {".mp3", ".mp4", ".wav"}


def component(name):
    return (isinstance(name, str) and 0 < len(name) <= 120 and name not in {".", ".."}
            and not name.startswith(("$", " ", ".operator-")) and not name.endswith((" ", "."))
            and not re.search(r'[<>:"/\\|?*~\x00-\x1f]', name) and not RESERVED.fullmatch(name)
            and name.casefold() not in BLOCKED_ROOT_PARTS)


def relative(base, name, *, directory=False):
    if directory and name == ".":
        return base
    if not isinstance(name, str) or len(name) > 220:
        raise ValueError("invalid_relative_folder_path")
    parts = name.split("/")
    if len(parts) > 12 or not all(component(part) for part in parts):
        raise ValueError("invalid_relative_folder_path")
    return base.joinpath(*parts)


def under(left, right):
    return left.is_relative_to(right)


def local_root(value, profile):
    path = Path(value)
    if (not re.fullmatch(r"[a-zA-Z]:", path.drive) or path.root != "\\" or len(path.parts) < 2
            or len(str(path)) > 200 or not all(component(part) for part in path.parts[1:])
            or win32file.GetDriveType(path.anchor) != 3):
        raise ValueError("choose_an_ordinary_local_folder")
    protected = [profile]
    protected.extend(Path(value) for key in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData",
                                            "LOCALAPPDATA", "APPDATA")
                     if (value := os.environ.get(key)))
    if any(under(path, place) or under(place, path) for place in protected):
        raise ValueError("protected_folder")
    return path


@contextmanager
def pin_directory(directory):
    """Hold the full chain without sharing write or delete access to the directories."""
    with ExitStack() as stack:
        for folder in (*reversed(directory.parents), directory):
            handle = win32file.CreateFile(str(folder), 0x80, 1, None, 3, 0x02200000, None)
            stack.callback(handle.Close)
            info = win32file.GetFileInformationByHandle(handle)
            blocked = stat.FILE_ATTRIBUTE_REPARSE_POINT if folder == Path(folder.anchor) else ATTRS
            if not info[0] & stat.FILE_ATTRIBUTE_DIRECTORY or info[0] & blocked:
                raise ValueError("linked_or_protected_folder")
        yield info[4], info[8], info[9]


def ordinary_file(info):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not getattr(info, "st_file_attributes", 0) & ATTRS)


@contextmanager
def pin_file(path, *, writing=False, moving=False, limit=MAX_TRANSFER_BYTES):
    access = 0x80000000 | (0x40000000 if writing else 0) | (0x10000 if moving else 0)
    handle = win32file.CreateFile(str(path), access, 0 if writing else 1, None, 3, 0x00200000, None)
    raw = handle.Detach()
    try:
        fd = msvcrt.open_osfhandle(raw, (os.O_RDWR if writing else os.O_RDONLY) | os.O_BINARY)
    except OSError:
        close_handle = WinDLL("kernel32").CloseHandle
        close_handle.argtypes = (wintypes.HANDLE,)
        close_handle(raw)
        raise
    with closing(os.fdopen(fd, "r+b" if writing else "rb")) as stream:
        info = os.fstat(fd)
        if not ordinary_file(info) or info.st_size > limit:
            raise ValueError("linked_protected_or_large_file")
        yield stream, info


def rename_file(stream, destination):
    """Rename by the checked source handle. Windows rejects an existing target."""
    class RenameInfo(Structure):
        _fields_ = [("replace", wintypes.DWORD), ("root", wintypes.HANDLE),
                    ("length", wintypes.DWORD), ("name", wintypes.WCHAR * 1)]

    filename = str(destination).encode("utf-16-le")
    size = max(sizeof(RenameInfo), RenameInfo.name.offset + len(filename) + 2)
    buffer = create_string_buffer(size)
    RenameInfo.from_buffer(buffer).length = len(filename)
    memmove(addressof(buffer) + RenameInfo.name.offset, filename, len(filename))
    rename = WinDLL("kernel32", use_last_error=True).SetFileInformationByHandle
    rename.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD)
    rename.restype = wintypes.BOOL
    if not rename(msvcrt.get_osfhandle(stream.fileno()), 3, buffer, size):
        raise WinError()
