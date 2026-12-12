"""Compare the values-only report pack with the styled source workbook."""

import math
import sys
from collections import Counter
from copy import copy

from openpyxl import load_workbook


def main(source_path, export_path, *expected_sheets):
    source = load_workbook(source_path, data_only=True)
    export = load_workbook(export_path, data_only=True)
    if expected_sheets:
        assert export.sheetnames == list(expected_sheets), (export_path, export.sheetnames)
    else:
        assert len(export.sheetnames) == 27
    assert export.sheetnames == [name for name in source.sheetnames if name in export.sheetnames]
    assert source.loaded_theme == export.loaded_theme
    differences = Counter()
    for sheet in export:
        original = source[sheet.title]
        for coordinate in sorted(set(original._cells) | set(sheet._cells)):
            a, b = original.cell(*coordinate), sheet.cell(*coordinate)
            if a.value != b.value and not (
                type(a.value) in (int, float) and type(b.value) in (int, float)
                and math.isclose(a.value, b.value, rel_tol=1e-12, abs_tol=1e-12)
            ):
                differences["value"] += 1
            for key in ("number_format", "font", "fill", "border", "alignment", "protection"):
                if copy(getattr(a, key)) != copy(getattr(b, key)):
                    differences[key] += 1
        for key in ("merged_cells", "print_area", "print_title_rows", "print_title_cols", "page_setup",
                    "page_margins", "print_options", "sheet_format", "freeze_panes"):
            if getattr(original, key) != getattr(sheet, key):
                differences[key] += 1
        for key in ("row_dimensions", "column_dimensions"):
            def dimensions(ws):
                return {
                    index: ({k: v for k, v in dict(item).items() if k not in ("s", "style")},
                            tuple(copy(getattr(item, field)) for field in ("font", "fill", "border", "alignment", "number_format", "protection")))
                    for index, item in getattr(ws, key).items()
                }
            if dimensions(original) != dimensions(sheet):
                differences[key] += 1
        def rules(ws):
            result = []
            for group in ws.conditional_formatting:
                for rule in ws.conditional_formatting[group]:
                    normalized = copy(rule)
                    normalized.dxfId = None
                    result.append((str(group.sqref), normalized, rule.dxf))
            return result
        if rules(original) != rules(sheet):
            differences["conditional_formatting"] += 1
    assert not differences, differences
    print(f"PASS: {len(export.sheetnames)} tab(s) match Rev4 data and formatting.")


if __name__ == "__main__":
    main(*sys.argv[1:])
