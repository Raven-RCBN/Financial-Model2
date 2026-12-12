"""Build a local Rev4 report database without overwriting the baseline."""

import argparse
import json
from pathlib import Path

from openpyxl import load_workbook

import seed_report_tables as reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify-changed-formulas", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output must be a new file")
    values = load_workbook(args.workbook, data_only=True)
    styles = load_workbook(args.workbook)
    reports.THEME_COLORS = reports.workbook_theme_colors(styles)
    db = json.loads((reports.ROOT / "data/plantation-financial-model.db.json").read_text())
    snapshots = [r for r in db["reportSnapshots"] if r["sheetName"] in values]
    db["reportSnapshots"] = snapshots
    db["reportTables"] = [
        reports.extract_grid(values, styles, r["sheetName"], {"preserveWorkbookGrid": True})
        for r in snapshots
    ]
    input_tables = []
    for old in db["inputTables"]:
        name = old["sheetName"]
        if name in values:
            table = reports.extract_grid(values, styles, name)
            table.update(id=old["id"], sourceRole=old.get("sourceRole", "input_screen"))
            input_tables.append(table)
    db["inputTables"] = input_tables
    db["sourceWorkbook"] = args.workbook.name
    for project in db["projects"]:
        project["sourceWorkbook"] = args.workbook.name
    summary = values["Summary (US$)"]
    for model in db["models"]:
        model["sourceRevision"] = "nov26-rev4"
        model["name"] = "Plantation Financial Model - November Rev4"
        model["period"] = "Nov 2026"
        for metric, address in {
            "totalDevelopmentExpenditure": "F17",
            "committedSources": "I10",
            "assumedDebt": "I7",
            "equity": "I8",
            "fundingShortfall": "I14",
            "costPerHa": "F29",
            "nominalAfterTaxIrr": "I24",
            "paybackYears": "I26",
            "nominalAfterTaxNpvAtWacc": "I27",
        }.items():
            model["metrics"][metric] = summary[address].value
    metrics = db["models"][0]["metrics"]
    records = []
    for record in db["inputRecords"]:
        if record.get("settingKey"):
            records.append(record)
        elif record.get("metricKey") in metrics:
            record["value"] = metrics[record["metricKey"]]
            records.append(record)
        elif record["sheetName"] in values:
            try:
                cell = values[record["sheetName"]][record["cell"]]
            except (KeyError, ValueError):
                continue
            if cell.value is not None:
                record["value"] = reports.scalar(cell.value)
                records.append(record)
    db["inputRecords"] = records
    rules = []
    for rule in db["formulaRules"]:
        if rule["sheetName"] not in styles:
            continue
        cell = styles[rule["sheetName"]][rule["cell"]]
        if cell.data_type != "f" or not isinstance(cell.value, str):
            continue
        if rule.get("formula") != cell.value:
            rule["formula"] = cell.value
            if not args.verify_changed_formulas:
                rule["status"] = "needs_review"
        rules.append(rule)
    db["formulaRules"] = rules
    with args.output.open("x") as output:
        json.dump(db, output, default=str)
    print(f"Imported {len(snapshots)} Rev4 reports into {args.output}")


if __name__ == "__main__":
    main()
