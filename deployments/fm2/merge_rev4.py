"""Stage Rev4 model data alongside the existing FM2 production state."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    live = json.loads(args.live.read_text())
    candidate = json.loads(args.candidate.read_text())
    for key in ("projects", "models", "companies"):
        if [row["id"] for row in live[key]] != [row["id"] for row in candidate[key]]:
            raise ValueError(f"Unexpected {key} IDs")
    if len(live["transactions"]) != 107:
        raise ValueError("Expected 107 live August transactions")
    if len(candidate["reportTables"]) != 27 or candidate["models"][0].get("sourceRevision") != "nov26-rev4":
        raise ValueError("Expected the 27-report Rev4 candidate")
    live["sourceWorkbook"] = candidate["sourceWorkbook"]
    live["projects"][0]["sourceWorkbook"] = candidate["projects"][0]["sourceWorkbook"]
    live["models"][0].update(candidate["models"][0])
    for key in ("reportSnapshots", "reportTables", "inputTables", "formulaRules"):
        live[key] = candidate[key]
    settings = {row["id"]: row for row in live["inputRecords"] if row.get("settingKey")}
    live["inputRecords"] = [
        settings.pop(row["id"], row) for row in candidate["inputRecords"]
    ] + list(settings.values())
    with args.output.open("x") as output:
        json.dump(live, output, allow_nan=False)
    print("Staged 27 Rev4 reports and preserved 107 live transactions")


if __name__ == "__main__":
    main()
