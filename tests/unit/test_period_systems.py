"""Period System reporting without eligible Draws."""

from decimal import Decimal

from stryktips.period_systems import PeriodSystems


def test_empty_system_samples_report_each_event_as_omitted():
    systems = PeriodSystems(Decimal(0), 1, 2)

    report = systems.format(())

    event_lines = [
        line
        for line in report.splitlines()
        if line.startswith(("Hit ", "Any payment:"))
    ]
    assert event_lines == [
        f"{label}: - - 0 2 -"
        for _ in range(2)
        for label in ("Hit 10", "Hit 11", "Hit 12", "Hit 13", "Any payment")
    ]
