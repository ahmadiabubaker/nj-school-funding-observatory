"""Copy the NJDOE download batch into immutable, year-labeled raw folders."""

from __future__ import annotations

import csv
import hashlib
import shutil
from datetime import datetime
from pathlib import Path
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = Path.home() / "Downloads"
MANIFEST = ROOT / "data" / "manifest.csv"
RECORDED_AT = datetime.now().astimezone().isoformat(timespec="seconds")

SPR_PAGE = "https://www.nj.gov/education/spr/download/"
ENROLLMENT_PAGE = "https://www.nj.gov/education/doedata/enr/"
AID_PAGE = "https://www.nj.gov/education/stateaid/"
TGES_PAGE = "https://www.nj.gov/education/guide/"


def spec(original: str, target: str, source: str, data_period: str,
         level: str, source_page: str, edition_year: str = "",
         notes: str = "") -> dict[str, str]:
    return dict(original_name=original, path=f"data/raw/{target}", source=source,
                data_period=data_period, edition_year=edition_year, level=level,
                source_page=source_page, notes=notes)


SPECS: list[dict[str, str]] = []

for year, detail_number, layout_number in [
    ("2018-19", 3, 3), ("2021-22", 5, 4), ("2022-23", 6, 5),
    ("2023-24", 7, 6), ("2024-25", 9, None),
]:
    SPECS.append(spec(f"Database_DistrictStateDetail ({detail_number}).xlsx",
                      f"spr/{year}/spr_{year}_district_state_detail.xlsx",
                      "NJDOE School Performance Reports", year,
                      "district_state_detail", SPR_PAGE))
    if layout_number is not None:
        SPECS.append(spec(f"Database_DistrictLayout ({layout_number}).xlsx",
                          f"spr/{year}/spr_{year}_district_layout.xlsx",
                          "NJDOE School Performance Reports", year,
                          "district_layout", SPR_PAGE))

for year, filename in [("2018-19", "ReferenceGuide.pdf"),
                       ("2024-25", "SPR_ReferenceGuide.pdf")]:
    SPECS.append(spec(filename, f"spr/{year}/spr_{year}_reference_guide.pdf",
                      "NJDOE School Performance Reports", year,
                      "reference_guide", SPR_PAGE))

for year, filename in [
    ("2015-16", "enrollment_1516.zip"), ("2016-17", "enrollment_1617.zip"),
    ("2017-18", "enrollment_1718.zip"), ("2018-19", "enrollment_1819.zip"),
    ("2019-20", "enrollment_1920.zip"), ("2020-21", "enrollment_2021.zip"),
    ("2021-22", "enrollment_2122.zip"), ("2022-23", "enrollment_2223.zip"),
    ("2023-24", "enrollment_2324.zip"), ("2024-25", "enrollment_2425.zip"),
]:
    SPECS.append(spec(filename, f"enrollment/{year}/enrollment_{year}.zip",
                      "NJDOE Fall Enrollment", year, "district_and_school_zip",
                      ENROLLMENT_PAGE))

for year, filename in [
    ("2015-16", "1516.zip"), ("2016-17", "1617.zip"),
    ("2017-18", "1718.zip"), ("2018-19", "1819.zip"),
    ("2019-20", "1920.zip"), ("2020-21", "2021.zip"),
    ("2021-22", "2122.zip"), ("2022-23", "2223.zip"),
    ("2023-24", "2324.zip"), ("2024-25", "2425.zip"),
]:
    SPECS.append(spec(filename, f"state_aid/{year}/state_aid_{year}.zip",
                      "NJDOE State Aid Summaries", year, "district_aid_zip",
                      AID_PAGE))

for edition, period in [("2018", "2015-16;2016-17"),
                        ("2020", "2017-18;2018-19"),
                        ("2022", "2019-20;2020-21")]:
    filename = f"{edition}_TGES.zip"
    SPECS.append(spec(filename, f"tges/{edition}/tges_{edition}.zip",
                      "NJDOE Taxpayers' Guide", period, "audited_spending_zip",
                      TGES_PAGE, edition_year=edition,
                      notes="Underlying audited years reported in download list; verify indicator files before parsing."))

for edition, fiscal_year, school_year in [
    ("2024", "22", "2021-22"), ("2025", "23", "2022-23"),
    ("2025", "24", "2023-24"),
]:
    filename = f"Detail_FY{fiscal_year}.xlsx"
    SPECS.append(spec(filename,
                      f"tges/{edition}/tges_{school_year}_audited_detail.xlsx",
                      "NJDOE Taxpayers' Guide", school_year,
                      "audited_spending_detail", TGES_PAGE,
                      edition_year=edition))

SPECS.extend([
    spec("EAR2026.pdf", "ear/fy2026/ear_fy2026.pdf",
         "NJDOE Educational Adequacy Report", "FY2026", "report_pdf", AID_PAGE),
    spec("EAR_FY2026_AppendixB.xlsx", "ear/fy2026/ear_fy2026_appendix_b.xlsx",
         "NJDOE Educational Adequacy Report", "FY2026", "parameter_tables", AID_PAGE),
])

FIELDS = ["source", "data_period", "edition_year", "level", "path",
          "original_name", "source_page", "direct_url", "downloaded_at",
          "recorded_at", "bytes", "sha256", "status", "notes"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    assert len(SPECS) == 39, len(SPECS)
    if not DOWNLOADS.is_dir():
        raise SystemExit(f"Downloads folder not found: {DOWNLOADS}")

    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        old_rows = list(csv.DictReader(stream))
    existing = {}
    for row in old_rows:
        path = row["path"]
        if path in existing:
            raise SystemExit(f"Duplicate manifest path: {path}")
        existing[path] = row

    missing = [item["original_name"] for item in SPECS
               if not (DOWNLOADS / item["original_name"]).is_file()]
    if missing:
        raise SystemExit("Missing downloads: " + ", ".join(missing))

    for item in SPECS:
        source = (DOWNLOADS / item["original_name"]).resolve()
        target = (ROOT / item["path"]).resolve()
        if not target.is_relative_to(ROOT):
            raise SystemExit(f"Target outside workspace: {target}")
        if source.suffix.lower() in {".zip", ".xlsx"}:
            try:
                with ZipFile(source) as archive:
                    if not archive.namelist():
                        raise SystemExit(f"Empty archive: {source}")
            except BadZipFile as error:
                raise SystemExit(f"Invalid ZIP/XLSX: {source}") from error
        elif source.suffix.lower() == ".pdf":
            with source.open("rb") as stream:
                if stream.read(5) != b"%PDF-":
                    raise SystemExit(f"Invalid PDF header: {source}")

    rows = []
    for old in old_rows:
        rows.append({
            "source": old["source"], "data_period": old.get("data_period", old.get("school_year", "")),
            "edition_year": old.get("edition_year", ""), "level": old["level"],
            "path": old["path"], "original_name": old["original_name"],
            "source_page": old["source_page"], "direct_url": old.get("direct_url", ""),
            "downloaded_at": old.get("downloaded_at", ""),
            "recorded_at": old.get("recorded_at", ""), "bytes": old["bytes"],
            "sha256": old["sha256"], "status": old["status"], "notes": old["notes"],
        })

    for item in SPECS:
        source = DOWNLOADS / item["original_name"]
        target = ROOT / item["path"]
        source_hash = sha256_file(source)
        if target.exists():
            if sha256_file(target) != source_hash:
                raise SystemExit(f"Existing target has different bytes: {target}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            partial = target.with_name(target.name + ".partial")
            if partial.exists():
                raise SystemExit(f"Partial copy already exists: {partial}")
            shutil.copyfile(source, partial)
            if sha256_file(partial) != source_hash:
                raise SystemExit(f"Checksum mismatch after copy: {source}")
            partial.replace(target)

        if item["path"] not in existing:
            rows.append({
                **item, "direct_url": "",
                "downloaded_at": datetime.fromtimestamp(source.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
                "recorded_at": RECORDED_AT,
                "bytes": str(target.stat().st_size), "sha256": source_hash,
                "status": "copied and checksum-verified",
            })
        print(item["data_period"], item["level"], item["path"])

    temporary_manifest = MANIFEST.with_suffix(".csv.partial")
    with temporary_manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temporary_manifest.replace(MANIFEST)
    print(f"Manifest: {len(rows)} files ({len(SPECS)} imported, {len(old_rows)} existing)")


if __name__ == "__main__":
    main()
