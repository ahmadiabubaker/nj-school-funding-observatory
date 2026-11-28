"""Safely expand raw NJDOE ZIPs beside their archives and inventory the members."""

from __future__ import annotations

import csv
import hashlib
import shutil
import stat
from datetime import datetime
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE_MANIFEST = ROOT / "data" / "manifest.csv"
EXTRACTED_MANIFEST = ROOT / "data" / "extracted_manifest.csv"
FIELDS = ["source", "data_period", "archive_path", "member_path",
          "extracted_path", "bytes", "crc32", "sha256", "recorded_at"]


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    with SOURCE_MANIFEST.open(newline="", encoding="utf-8") as stream:
        source_rows = list(csv.DictReader(stream))
    archives = [row for row in source_rows if Path(row["path"]).suffix.lower() == ".zip"]
    if not archives:
        raise SystemExit("No ZIP archives in data/manifest.csv")

    prepared = []
    total_bytes = 0
    for row in archives:
        archive_path = (ROOT / row["path"]).resolve()
        if not archive_path.is_relative_to(ROOT) or not archive_path.is_file():
            raise SystemExit(f"Invalid archive path: {archive_path}")
        seen_names = set()
        with ZipFile(archive_path) as archive:
            for member in archive.infolist():
                if member.is_dir():
                    continue
                raw = member.filename
                parts = PurePosixPath(raw).parts
                if (not parts or raw.startswith("/") or "\\" in raw
                        or any(part in {"", ".", ".."} for part in parts)
                        or ":" in parts[0]):
                    raise SystemExit(f"Unsafe member path: {archive_path}: {raw}")
                if stat.S_ISLNK(member.external_attr >> 16):
                    raise SystemExit(f"Symlink member rejected: {archive_path}: {raw}")
                if member.flag_bits & 0x1:
                    raise SystemExit(f"Encrypted member rejected: {archive_path}: {raw}")
                basename = parts[-1]
                if basename.casefold() in seen_names:
                    raise SystemExit(f"Duplicate extracted name: {archive_path}: {basename}")
                seen_names.add(basename.casefold())
                target = (archive_path.parent / "files" / basename).resolve()
                if not target.is_relative_to(ROOT):
                    raise SystemExit(f"Extraction target outside workspace: {target}")
                if member.file_size > 1_000_000_000:
                    raise SystemExit(f"Oversized member: {archive_path}: {raw}")
                total_bytes += member.file_size
                prepared.append((row, archive_path, raw, member.file_size,
                                 member.CRC, target))

    free_bytes = shutil.disk_usage(ROOT).free
    if total_bytes * 2 > free_bytes:
        raise SystemExit(f"Insufficient disk space: need {total_bytes * 2}, free {free_bytes}")
    print(f"Preflight: {len(archives)} archives, {len(prepared)} files, "
          f"{total_bytes / 1_000_000:.1f} MB uncompressed")

    output_rows = []
    for row, archive_path, raw, expected_size, crc32, target in prepared:
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + ".partial")
            if partial.exists():
                raise SystemExit(f"Partial file already exists: {partial}")
            with ZipFile(archive_path) as archive, archive.open(raw) as src, partial.open("wb") as dst:
                shutil.copyfileobj(src, dst, 8 * 1024 * 1024)
            if partial.stat().st_size != expected_size:
                raise SystemExit(f"Size mismatch: {partial}")
            partial.replace(target)
        elif target.stat().st_size != expected_size:
            raise SystemExit(f"Existing file size mismatch: {target}")
        output_rows.append({
            "source": row["source"], "data_period": row["data_period"],
            "archive_path": archive_path.relative_to(ROOT).as_posix(),
            "member_path": raw, "extracted_path": target.relative_to(ROOT).as_posix(),
            "bytes": str(expected_size), "crc32": f"{crc32:08x}",
            "sha256": digest_file(target),
            "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        })

    partial_manifest = EXTRACTED_MANIFEST.with_suffix(".csv.partial")
    with partial_manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(output_rows)
    partial_manifest.replace(EXTRACTED_MANIFEST)
    print(f"Extracted {len(output_rows)} files; manifest: "
          f"{EXTRACTED_MANIFEST.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
