"""Apply workbook formatting to live Rev4 reports while retaining live values."""

import json
import sys
from pathlib import Path


def main(live_path, candidate_path, output_path):
    live = json.loads(Path(live_path).read_text())
    candidate = json.loads(Path(candidate_path).read_text())
    if live["models"][0].get("sourceRevision") != "nov26-rev4":
        raise ValueError("Expected a live Rev4 database")
    tables = {table["id"]: table for table in candidate["reportTables"]}
    if len(tables) != 27 or set(tables) != {table["id"] for table in live["reportTables"]}:
        raise ValueError("Report IDs differ")
    for index, table in enumerate(live["reportTables"]):
        new = tables[table["id"]]
        cells = {cell["address"]: cell for row in new["rows"] for cell in row["cells"]}
        for row in table["rows"]:
            for cell in row["cells"]:
                cells[cell["address"]]["value"] = cell["value"]
        live["reportTables"][index] = new
    with Path(output_path).open("x") as output:
        json.dump(live, output, allow_nan=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
