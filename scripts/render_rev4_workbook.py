"""Overlay current FM2 report values on a private Rev4 formatting template."""

import io
import json
import sys
from datetime import date, time
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from openpyxl import load_workbook
from openpyxl.xml.functions import tostring


def write_stable_package(workbook, destination):
    modified = workbook.properties.modified
    output = io.BytesIO()
    workbook.save(output)
    # openpyxl replaces the modification timestamp on every save.
    workbook.properties.modified = modified
    with ZipFile(output) as generated, ZipFile(destination, "w") as stable:
        for name in generated.namelist():
            data = (tostring(workbook.properties.to_tree()) if name == "docProps/core.xml"
                    else generated.read(name))
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            stable.writestr(entry, data, compress_type=ZIP_DEFLATED)


def main(template_path):
    tables = json.load(sys.stdin)
    workbook = load_workbook(template_path, keep_links=False)
    by_name = {table["sheetName"]: table for table in tables}
    if len(by_name) not in (1, 27) or not by_name.keys() <= set(workbook.sheetnames):
        raise ValueError("Expected one Rev4 report or the full report set")
    for sheet in list(workbook):
        if sheet.title not in by_name:
            workbook.remove(sheet)
            continue
        for row in by_name[sheet.title]["rows"]:
            for source in row["cells"]:
                cell = sheet[source["address"]]
                if cell.__class__.__name__ == "MergedCell":
                    continue
                value = source["value"]
                if source.get("timeValue") is not None:
                    value = time.fromisoformat(value)
                elif source.get("dateValue") and isinstance(value, str):
                    value = date.fromisoformat(value)
                cell.value = value
                if isinstance(value, str):
                    cell.data_type = "e" if value in ("#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A") else "s"
        if any(cell.data_type == "f" for row in sheet for cell in row):
            raise ValueError(f"Missing report values for {sheet.title}")
    workbook.defined_names.clear()
    workbook.active = 0
    write_stable_package(workbook, sys.stdout.buffer)


if __name__ == "__main__":
    main(sys.argv[1])
