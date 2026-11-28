"""Small, read-only XLSX streaming helpers for source inspection.

The project intentionally does not require Excel or third-party Python packages
to identify worksheet schemas and sample rows.
"""

from __future__ import annotations

import posixpath
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile


MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
DOC_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def column_index(reference: str) -> int:
    index = 0
    for char in reference:
        if not char.isalpha():
            break
        index = index * 26 + ord(char.upper()) - ord("A") + 1
    return index - 1


class Workbook:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.archive = ZipFile(self.path)
        relationships = ET.fromstring(self.archive.read("xl/_rels/workbook.xml.rels"))
        targets = {}
        for relationship in relationships.iter(PKG_REL + "Relationship"):
            target = relationship.attrib["Target"]
            targets[relationship.attrib["Id"]] = (
                target.lstrip("/") if target.startswith("/")
                else posixpath.normpath(posixpath.join("xl", target))
            )
        workbook = ET.fromstring(self.archive.read("xl/workbook.xml"))
        self.sheets = {
            sheet.attrib["name"]: targets[sheet.attrib[DOC_REL + "id"]]
            for sheet in workbook.iter(MAIN + "sheet")
        }
        self._strings: list[str] | None = None

    def close(self) -> None:
        self.archive.close()

    def __enter__(self) -> "Workbook":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    @property
    def strings(self) -> list[str]:
        if self._strings is None:
            strings: list[str] = []
            if "xl/sharedStrings.xml" in self.archive.namelist():
                with self.archive.open("xl/sharedStrings.xml") as stream:
                    for _, element in ET.iterparse(stream, events=("end",)):
                        if element.tag == MAIN + "si":
                            strings.append("".join(t.text or "" for t in element.iter(MAIN + "t")))
                            element.clear()
            self._strings = strings
        return self._strings

    def iter_rows(self, sheet_name: str, max_rows: int | None = None):
        """Yield (Excel row number, sparse column-index to string-value map)."""
        sheet_path = self.sheets[sheet_name]
        with self.archive.open(sheet_path) as stream:
            count = 0
            for _, row in ET.iterparse(stream, events=("end",)):
                if row.tag != MAIN + "row":
                    continue
                cells = {}
                for cell in row.iter(MAIN + "c"):
                    reference = cell.attrib.get("r", "")
                    if not reference:
                        continue
                    value = cell.find(MAIN + "v")
                    cell_type = cell.attrib.get("t", "")
                    if cell_type == "inlineStr":
                        text = "".join(t.text or "" for t in cell.iter(MAIN + "t"))
                    elif value is None or value.text is None:
                        text = ""
                    elif cell_type == "s":
                        text = self.strings[int(value.text)]
                    else:
                        text = value.text
                    if text != "":
                        cells[column_index(reference)] = text
                yield int(row.attrib.get("r", count + 1)), cells
                row.clear()
                count += 1
                if max_rows is not None and count >= max_rows:
                    return
