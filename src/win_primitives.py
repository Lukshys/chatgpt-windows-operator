"""Reusable Windows DPI, process identity and input primitives."""

from contextlib import closing, contextmanager
import ctypes as c
from ctypes import wintypes as w
from functools import lru_cache
from hashlib import file_digest
import os
from pathlib import Path
def native(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.argtypes, fn.restype = args, result
    return fn


@contextmanager
def physical_pixels():
    user = c.WinDLL("user32", use_last_error=True)
    change = native(user, "SetThreadDpiAwarenessContext", w.HANDLE, w.HANDLE)
    previous = change(-4)
    if not previous:
        raise Rejected("dpi_context_unavailable")
    try:
        yield
    finally:
        change(previous)


def image_identity(pid):
    kernel = c.WinDLL("kernel32", use_last_error=True)
    handle = native(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)(0x1000, False, pid)
    if not handle:
        return None
    try:
        buf = c.create_unicode_buffer(32768)
        count = w.DWORD(len(buf))
        path = native(kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD,
                      w.LPWSTR, c.POINTER(w.DWORD))
        times = native(kernel, "GetProcessTimes", w.BOOL, w.HANDLE,
                       *([c.POINTER(w.FILETIME)] * 4))
        created, exited, cpu, user = (w.FILETIME() for _ in range(4))
        if not path(handle, 0, buf, c.byref(count)) or not times(
                handle, c.byref(created), c.byref(exited), c.byref(cpu), c.byref(user)):
            return None
        family = c.create_unicode_buffer(256)
        size = w.UINT(len(family))
        package = native(kernel, "GetPackageFamilyName", w.LONG, w.HANDLE,
                         c.POINTER(w.UINT), w.LPWSTR)
        name = family.value if package(handle, c.byref(size), family) == 0 else ""
        return buf.value, name, (created.dwHighDateTime << 32) | created.dwLowDateTime
    finally:
        native(kernel, "CloseHandle", w.BOOL, w.HANDLE)(handle)


def parent_process_id(pid):
    """Read the Windows process snapshot without starting PowerShell or WMI."""
    class ProcessEntry(c.Structure):
        _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", c.c_size_t),
                    ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD),
                    ("priority", w.LONG), ("flags", w.DWORD), ("exe", w.WCHAR * 260)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    snapshot = native(kernel, "CreateToolhelp32Snapshot", w.HANDLE, w.DWORD, w.DWORD)(2, 0)
    if not snapshot or snapshot == c.c_void_p(-1).value:
        return None
    try:
        entry = ProcessEntry()
        entry.size = c.sizeof(entry)
        first = native(kernel, "Process32FirstW", w.BOOL, w.HANDLE, c.POINTER(ProcessEntry))
        next_entry = native(kernel, "Process32NextW", w.BOOL, w.HANDLE, c.POINTER(ProcessEntry))
        found = first(snapshot, c.byref(entry))
        while found:
            if entry.pid == pid:
                return entry.parent
            found = next_entry(snapshot, c.byref(entry))
        return None
    finally:
        native(kernel, "CloseHandle", w.BOOL, w.HANDLE)(snapshot)


class NativeRejected(PermissionError):
    pass


Rejected = NativeRejected

import secrets
INPUT_MARKER = secrets.randbits(c.sizeof(c.c_size_t) * 8 - 1) + 1

EXCLUDED_IMAGES = frozenset({
    "cmd.exe", "powershell.exe", "pwsh.exe", "powershell_ise.exe", "windowsterminal.exe", "openconsole.exe",
    "conhost.exe", "wsl.exe", "wt.exe", "mmc.exe", "regedit.exe", "taskmgr.exe", "runas.exe",
    "consent.exe", "credentialuibroker.exe", "logonui.exe", "lockapp.exe", "securityhealthhost.exe",
    "sechealthui.exe", "winlogon.exe", "sshd.exe", "wscript.exe", "cscript.exe",
    "mshta.exe", "rundll32.exe", "regsvr32.exe", "msiexec.exe", "dllhost.exe", "python.exe", "pythonw.exe",
    "py.exe", "node.exe", "java.exe", "javaw.exe", "bash.exe", "sh.exe", "ssh.exe", "explorer.exe",
})

def ordinary_user_process(pid, image):
    """Require an ordinary process in the current user's interactive session."""
    import win32api
    import win32con
    import win32security

    if Path(image).name.casefold() in EXCLUDED_IMAGES:
        return False
    try:
        with closing(win32api.OpenProcess(0x1000, False, pid)) as process:
            with (closing(win32security.OpenProcessToken(process, win32con.TOKEN_QUERY)) as token,
                  closing(win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)) as current):
                get = win32security.GetTokenInformation
                session = get(current, win32security.TokenSessionId)
                integrity, _ = get(token, win32security.TokenIntegrityLevel)
                level = integrity.GetSubAuthority(integrity.GetSubAuthorityCount() - 1)
                return (session > 0 and session == get(token, win32security.TokenSessionId)
                        and get(token, win32security.TokenUser)[0] == get(current, win32security.TokenUser)[0]
                        and 0x1000 <= level < 0x3000 and not get(token, win32security.TokenElevation)
                        and not get(token, win32security.TokenUIAccess))
    except (OSError, ValueError, win32api.error):
        return False

def executable_stamp(path):
    info = os.stat(path)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@lru_cache(maxsize=24)
def executable_digest(path, stamp):
    with open(path, "rb") as stream:
        result = file_digest(stream, "sha256").hexdigest()
    if executable_stamp(path) != stamp:
        raise OSError("Executable changed during verification")
    return result


def app_identity_matches(spec, path, family):
    if "family" in spec:
        return family.casefold() == spec["family"].casefold()
    if os.path.normcase(path) != os.path.normcase(spec["path"]):
        return False
    try:
        return executable_digest(path, executable_stamp(path)) == spec["sha256"]
    except OSError:
        return False
