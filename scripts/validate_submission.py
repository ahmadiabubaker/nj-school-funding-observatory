"""Check the final ZIP against local files and import the snapshot app in isolation."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "output" / "final_submission" / "Project_Files.zip"


def main() -> None:
    if not ARCHIVE.exists():
        raise FileNotFoundError(ARCHIVE)
    with ZipFile(ARCHIVE) as bundle:
        names = bundle.namelist()
        if bundle.testzip():
            raise ValueError("ZIP CRC failure")
        if any(name.startswith("data/raw/") or name.endswith(".env") for name in names):
            raise ValueError("ZIP contains raw data or a secret environment file")
        for name in names:
            source = ROOT / name
            if not source.is_file() or bundle.read(name) != source.read_bytes():
                raise ValueError(f"ZIP content differs from workspace: {name}")
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp", prefix="submission_smoke_") as temporary:
            extracted = Path(temporary).resolve()
            if not extracted.is_relative_to(ROOT.resolve()):
                raise ValueError("Temporary extraction directory is outside the project")
            bundle.extractall(extracted)
            result = subprocess.run(
                [sys.executable, "-c",
                 "from api.main import peers, scenario; assert len(peers('01-0010')['members']) == 12; "
                 "assert scenario('01-0010', None)['difference'] == 0"],
                cwd=extracted, capture_output=True, text=True,
            )
            if result.returncode:
                raise RuntimeError(result.stderr)
    print(f"ZIP matches {len(names)} workspace files; extracted app smoke check passed")


if __name__ == "__main__":
    main()
