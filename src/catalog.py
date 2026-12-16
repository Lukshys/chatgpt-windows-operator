"""Discover Windows applications without running shortcuts or opening their targets."""

import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import unicodedata

from win_primitives import EXCLUDED_IMAGES, executable_digest, executable_stamp, native


PACKAGED_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*_[A-Za-z0-9]{13}![A-Za-z0-9][A-Za-z0-9._-]{0,127}")
LEGACY_FAMILIES = {"calculator": "Microsoft.WindowsCalculator_8wekyb3d8bbwe",
                   "notepad": "Microsoft.WindowsNotepad_8wekyb3d8bbwe"}
SHELL_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$shell = New-Object -ComObject Shell.Application
$shortcuts = New-Object -ComObject WScript.Shell
$folder = $shell.NameSpace('shell:AppsFolder')
$rows = @($folder.Items() | Select-Object -First 1000 | ForEach-Object {
    $target = $_.ExtendedProperty('System.Link.TargetParsingPath')
    $arguments = $_.ExtendedProperty('System.Link.Arguments')
    if ($_.Path -like '*.lnk' -and [IO.File]::Exists($_.Path)) {
        $link = $shortcuts.CreateShortcut($_.Path)
        $target = $link.TargetPath
        $arguments = $link.Arguments
    }
    @{Name=$_.Name; AppID=$_.ExtendedProperty('System.AppUserModel.ID'); Target=$target; Arguments=$arguments}
})
foreach ($folderName in @('StartMenu','CommonStartMenu')) {
    $root = [Environment]::GetFolderPath($folderName)
    if (-not $root) { continue }
    $rows += @(Get-ChildItem -LiteralPath $root -Filter '*.lnk' -File -Recurse -ErrorAction SilentlyContinue |
        Select-Object -First 1000 | ForEach-Object {
            try {
                $link = $shortcuts.CreateShortcut($_.FullName)
                @{Name=$_.BaseName; AppID=''; Target=$link.TargetPath; Arguments=$link.Arguments}
            } catch {}
        })
}
$families = @(Get-AppxPackage | ForEach-Object { $_.PackageFamilyName })
@{rows=$rows; families=$families} | ConvertTo-Json -Depth 4 -Compress
"""


def app_ref(kind, value):
    return sha256(f"{kind}\0{value.casefold()}".encode()).hexdigest()[:32]


def safe_name(value):
    if not isinstance(value, str):
        return ""
    clean = "".join(ch if unicodedata.category(ch)[0] != "C" else " " for ch in value)
    return " ".join(clean.split())[:96]


def desktop_executable(target):
    if not isinstance(target, str) or len(target) > 2048:
        return None
    path = Path(target)
    if not re.match(r"^[A-Za-z]:\\", str(path)) or ":" in str(path)[2:] or path.suffix.casefold() != ".exe":
        return None
    try:
        path = path.resolve(strict=True)
        drive_type = native(c.WinDLL("kernel32"), "GetDriveTypeW", w.UINT, w.LPCWSTR)
        if (not re.match(r"^[A-Za-z]:\\", str(path)) or drive_type(path.anchor) != 3
                or path.suffix.casefold() != ".exe" or path.name.casefold() in EXCLUDED_IMAGES
                or path.is_relative_to(Path(os.environ["SystemRoot"]).resolve())):
            return None
        with path.open("rb") as stream:
            dos = stream.read(64)
            if len(dos) != 64 or dos[:2] != b"MZ":
                return None
            offset = struct.unpack_from("<I", dos, 60)[0]
            if not 64 <= offset <= 2**20:
                return None
            stream.seek(offset)
            header = stream.read(94)
            if (len(header) != 94 or header[:4] != b"PE\0\0"
                    or struct.unpack_from("<H", header, 20)[0] < 70
                    or struct.unpack_from("<H", header, 22)[0] & 0x2000
                    or header[24:26] not in {b"\x0b\x01", b"\x0b\x02"}
                    or header[92:94] != b"\x02\0"):
                return None
    except (OSError, ValueError):
        return None
    return str(path)


def build_catalog(rows, families, *, resolve_desktop=desktop_executable):
    registered = {value.casefold() for value in families if isinstance(value, str)}
    catalog = {}
    for row in rows:
        if not isinstance(row, dict) or not (name := safe_name(row.get("Name"))):
            continue
        aumid = row.get("AppID")
        if isinstance(aumid, str) and PACKAGED_ID.fullmatch(aumid):
            family = aumid.split("!", 1)[0]
            if family.casefold() in registered:
                catalog.setdefault(app_ref("package", aumid), {"Name": name, "AppID": aumid, "family": family})
            continue
        if row.get("Arguments"):
            continue
        path = resolve_desktop(row.get("Target"))
        if path:
            ref = app_ref("desktop", path)
            catalog.setdefault(ref, {"Name": name, "AppID": ref, "path": path})
            launcher = Path(path)
            sibling = re.fullmatch(r"(.+?)[_-]launcher", launcher.stem, re.I)
            if sibling:
                # A launcher grant never extends to its children. Offer a separately
                # named GUI executable for the owner to review and approve locally.
                direct = resolve_desktop(str(launcher.with_name(sibling[1] + ".exe")))
                if direct and direct != path:
                    direct_ref = app_ref("desktop", direct)
                    catalog.setdefault(direct_ref, {"Name": name + " (direct executable)",
                                                     "AppID": direct_ref, "path": direct})
    return catalog


def app_fingerprint(row):
    if "family" in row:
        return sha256(("package\0" + row["AppID"].casefold()).encode()).hexdigest()
    return executable_digest(row["path"], executable_stamp(row["path"]))


def legacy_ref(catalog, alias):
    family = LEGACY_FAMILIES.get(alias, "").casefold()
    matches = [ref for ref, row in catalog.items() if family and row.get("family", "").casefold() == family]
    return matches[0] if len(matches) == 1 else None


class InstalledApplicationCatalog:
    def __init__(self):
        self.system = Path(os.environ["SystemRoot"]) / "System32"

    def catalog(self):
        process = subprocess.run([str(self.system / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile",
                                  "-NonInteractive", "-Command", SHELL_QUERY], capture_output=True,
                                 encoding="utf-8", timeout=18, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
                                 stdin=subprocess.DEVNULL)
        raw = json.loads(process.stdout)
        return build_catalog(raw["rows"], raw["families"])
