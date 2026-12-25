"""Resolved Period bound validation for System reports."""

from datetime import date

from stryktips.models import DatepickerEntry
from tests.builders import make_dependencies
from tests.cli_harness import run_main


def test_system_rejects_reversed_resolved_bounds(capsys):
    entries = [
        DatepickerEntry(date=date(2025, 5, 3), draw_number=4900),
        DatepickerEntry(date=date(2025, 5, 10), draw_number=4901),
    ]
    dependencies = make_dependencies({(2025, 5): entries}, today=entries[-1].date)

    status = run_main(
        dependencies,
        (
            "check-system --start-date 2025-05-10 --end-date 2025-05-03 --min-profit 0"
        ).split(),
    )
    captured = capsys.readouterr()

    assert (status, captured.out, captured.err) == (
        1,
        "",
        "--start bound resolved to draw 4901, which must not be "
        "greater than --end bound (draw 4900)\n",
    )
