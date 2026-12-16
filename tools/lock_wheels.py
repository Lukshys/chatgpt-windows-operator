"""Generate an exact Windows x64 CPython 3.15 installation lock and notices."""

from email import message_from_bytes
from hashlib import file_digest
from pathlib import Path
import re
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]


def normal(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def lock(folder):
    versions = dict(row.split("==", 1) for row in (ROOT / "requirements-tested.txt").read_text().splitlines() if row)
    files = {}
    for wheel in folder.glob("*.whl"):
        with ZipFile(wheel) as archive:
            metadata = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
            if len(metadata) != 1:
                raise ValueError("Invalid wheel metadata")
            package = message_from_bytes(archive.read(metadata[0]))
            name = normal(package["Name"])
            licence = (package["License-Expression"] or package["License"] or "").strip().splitlines()
            if name in files or not licence or not any("LICENSE" in path.upper() or "COPYING" in path.upper()
                                                      for path in archive.namelist()):
                raise ValueError(f"Review dependency metadata for {name}")
            with wheel.open("rb") as binary:
                files[name] = (package["Version"], file_digest(binary, "sha256").hexdigest(), licence[0])
    if {name: data[0] for name, data in files.items()} != {normal(name): ver for name, ver in versions.items()}:
        raise ValueError("Wheel set differs from the tested dependency pins")
    pins = [f"{name}=={ver} --hash=sha256:{digest}" for name, (ver, digest, _) in sorted(files.items())]
    header = "# Windows x64, CPython 3.15. Generate from the exact tested wheel set.\n"
    (ROOT / "requirements.lock").write_text(header + "\n".join(pins) + "\n", encoding="utf-8")
    notice = ["# Third-party notices", "", "Windows Operator code is MIT. The installer downloads original, hash-verified Python wheels and preserves their licence files. The distribution archive contains no third-party binaries.",
              "", "| Package | Version | Declared licence |", "| --- | --- | --- |"]
    notice.extend(f"| [{name}](https://pypi.org/project/{name}/{ver}/) | {ver} | {licence} |"
                  for name, (ver, _, licence) in sorted(files.items()))
    notice.extend(["", "Python and the optional OpenAI Secure MCP Tunnel companion are obtained separately from their vendors. The installer checks the companion executable against the reviewed Windows x64 v0.0.21 build.",
                   "", "The application window controller descends from Windows Operator by Lukshys. Installation and validation use patterns from the MIT-licensed [ChatGPT–ComfyUI bridge](https://github.com/Lukshys/chatgpt-comfyui-bridge) by the same owner."])
    (ROOT / "THIRD-PARTY.md").write_text("\n".join(notice) + "\n", encoding="utf-8")


if __name__ == "__main__":
    lock(Path(sys.argv[1]))
