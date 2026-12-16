"""Stable shortcut and MCP entry point across installed versions."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys


root = Path(__file__).resolve().parent
active = json.loads((root / "current.json").read_text(encoding="utf-8"))["active"]
if not isinstance(active, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:rc[0-9]+)?-[0-9a-f]{12}", active):
    raise SystemExit("Invalid Windows Operator installed version.")
version = root / "versions" / active
python = version / "environment" / "Scripts" / "python.exe"
action = sys.argv[1:] or ["stdio"]
if action == ["settings"]:
    command = [python, "-E", "-s", "-B", version / "src" / "connect.py", "--root", root]
elif action == ["stdio"]:
    command = [python, "-E", "-s", "-B", version / "src" / "server.py", "--settings", root / "settings.json"]
else:
    raise SystemExit("Use the settings or stdio command.")
raise SystemExit(subprocess.call(command, cwd=os.fspath(root)))
