"""Parse compact System report rows without splitting grouped amounts."""

import re


def report_table(report: str) -> dict[str, list[str]]:
    labels = {"10", "11", "12", "13", "10–11", "10–12", "10–13"}
    rows: dict[str, list[str]] = {}
    for line in report.splitlines():
        stripped = line.strip()
        label = stripped.partition(" ")[0]
        if label not in labels:
            continue
        row = re.split(r"\s{2,}", stripped)
        assert len(row) == 8 and row[0] == label, f"Malformed tier row: {line}"
        assert label not in rows, f"Duplicate tier row: {label}"
        rows[label] = row
    return rows
