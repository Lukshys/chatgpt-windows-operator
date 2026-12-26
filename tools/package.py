"""Build the deterministic installer ZIP from a reviewed source allowlist."""

from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    ".gitignore", "Install.cmd", "LICENSE", "README.md", "SECURITY.md", "THIRD-PARTY.md", "VERSION",
    "docs/CODEX.md", "docs/CONNECT.md", "docs/INSTALL.md", "docs/RELEASE.md", "docs/SECURITY.md", "docs/VALIDATION.md", "docs/VERSIONS.md",
    "docs/notepad-live.png", "docs/setup-preview.png", "docs/operator-demo.gif", "docs/FOLDERS.md", "docs/operator-banner.svg",
    "docs/operator-feature-cards.svg", "docs/operator-flow.svg", "docs/paint-demo-illustration.svg",
    "docs/operator-capabilities.svg", "docs/operator-connection.svg",
    "examples/settings.example.json", "installer/launch.py", "installer/setup.py", "requirements-tested.txt", "requirements.lock",
    "src/activity.py", "src/capture_worker.py", "src/catalog.py", "src/connect.py", "src/control_state.py", "src/diagnose.py",
    "src/folder_explorer.py", "src/folder_grants.py", "src/folder_operations.py", "src/folder_paths.py", "src/folder_setup.py",
    "src/local_pairing.py", "src/native_backend.py", "src/owner_auth.py", "src/ownership.py", "src/packaged_app_launch.py", "src/server.py", "src/session.py",
    "src/settings.py", "src/standing_grants.py", "src/win_primitives.py", "src/window_accessibility.cs", "src/window_core.py", "tests/test_operator.py",
    "tests/test_folders.py",
    "tools/lock_wheels.py", "tools/package.py",
)
ALLOWED_GUIDS = {"45ba127d-10a8-46ea-8ab7-56ea9078943c", "2e941141-7f97-4756-ba1d-9decde894a3d"}
IMAGE_HASHES = {"docs/operator-demo.gif": "98e5608e92eb65758d4e1429d965b173ae19e7e112c023352e05ee002d48d167",
                "docs/setup-preview.png": "eb3bad14963c92413c9fcf3cf0ec075092f2943c9558f9f7ff15f54b3054eaed",
                "docs/notepad-live.png": "0f08d3a6f6ebb5b5e91aaef9fd5b4852dc5dba0c0904fb858b3248b672438f5a"}
PRIVATE_MARKERS = (*os.getenv("WINDOWS_OPERATOR_PRIVACY_WORDS", "").split(","), os.getenv("USERNAME", ""),
                   os.getenv("COMPUTERNAME", ""))
MARKER_PATTERN = "|".join(re.escape(x) for x in PRIVATE_MARKERS if len(x) >= 3 and x.casefold() != "lukshys")
PRIVATE_NAMES = re.compile(r"\b(?:" + MARKER_PATTERN + r")\b" if MARKER_PATTERN else r"(?!)", re.I)
PRIVATE_DATA = re.compile(r"(?i)\b(?:sk-[a-z0-9_-]{16,}|gh[pours]_[a-z0-9_]{16,}|github_pat_[a-z0-9_]{16,}|"
                          r"(?:tunnel|user|org|proj)_[a-z0-9_-]{16,}|S-1-5-21-\d+)|"
                          r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?<![A-Za-z0-9])[A-Z]:[\\/]|/Users/|/home/")
GUID = re.compile(r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b")


def scan():
    for entry in ROOT.rglob("*"):
        relative = entry.relative_to(ROOT)
        if any(part in {".git", "__pycache__", "dist"} for part in relative.parts):
            continue
        if entry.is_file() and relative.as_posix() not in SOURCES:
            raise ValueError(f"Unexpected source file: {relative.name}")
    for name in SOURCES:
        path = ROOT / name
        if not path.is_file() or path.is_symlink() or path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Unexpected source type: {name}")
        raw = path.read_bytes()
        if name in IMAGE_HASHES:
            if sha256(raw).hexdigest() != IMAGE_HASHES[name]:
                raise ValueError(f"Image differs from the manually reviewed synthetic example: {name}")
            continue
        value = raw.decode("utf-8-sig")
        # The scanner's own generic path examples are patterns rather than addresses.
        if name == "tools/package.py":
            value = value.replace("/Users/", "").replace("/home/", "")
        if PRIVATE_NAMES.search(value) or PRIVATE_DATA.search(value):
            raise ValueError(f"Private pattern found in {name}")
        if set(GUID.findall(value.casefold())) - (ALLOWED_GUIDS if name.endswith(("packaged_app_launch.py", "package.py")) else set()):
            raise ValueError(f"Unreviewed identifier in {name}")


def build(destination):
    scan()
    destination.mkdir(parents=True, exist_ok=True)
    version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    filename = f"windows-operator-v{version}-win-x64.zip"
    target = destination / filename
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for name in sorted(SOURCES):
            member = ZipInfo(f"windows-operator/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            member.compress_type = ZIP_DEFLATED
            member.external_attr = 0o100644 << 16
            bundle.writestr(member, (ROOT / name).read_bytes())
    checksum = sha256(target.read_bytes()).hexdigest()
    (destination / "SHA256SUMS.txt").write_bytes(f"{checksum}  {filename}\n".encode("ascii"))
    print(f"{len(SOURCES)} reviewed files, {checksum}  {filename}")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
