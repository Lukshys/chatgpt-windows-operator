"""Read-only installed application enumeration extracted from the Windows backend."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess


class InstalledApplicationCatalog:
    def __init__(self):
        self.system = Path(os.environ["SystemRoot"]) / "System32"

    def catalog(self):
        process = subprocess.run(
            [str(self.system / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile",
             "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
             "$shell=New-Object -ComObject Shell.Application; "
             "$folder=$shell.NameSpace('shell:AppsFolder'); "
             "$folder.Items() | Select-Object -First 1000 "
             "Name,@{n='AppID';e={$_.ExtendedProperty('System.AppUserModel.ID')}},"
             "@{n='Target';e={$_.ExtendedProperty('System.Link.TargetParsingPath')}} | ConvertTo-Json -Compress"],
            capture_output=True, encoding="utf-8", timeout=8, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        rows = json.loads(process.stdout or "[]")
        if isinstance(rows, dict):
            rows = [rows]
        return {sha256(row["AppID"].encode()).hexdigest()[:32]: row for row in rows
                if isinstance(row.get("AppID"), str) and isinstance(row.get("Name"), str)}
