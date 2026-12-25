"""Parse compact System report rows without splitting grouped amounts."""

import re


def report_table(report: str) -> dict[str, list[str]]:
    rows = (re.split(r"\s{2,}", line.strip()) for line in report.splitlines())
    return {
        row[0]: row
        for row in rows
        if len(row) == 8
        and row[0] in {"10", "11", "12", "13", "10–11", "10–12", "10–13"}
    }
