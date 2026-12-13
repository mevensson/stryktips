from datetime import date

import pytest

from stryktips.models import DatepickerEntry


@pytest.fixture
def cross_year_week_months() -> dict[tuple[int, int], list[DatepickerEntry]]:
    earlier = DatepickerEntry(date=date(2024, 12, 30), draw_number=4881)
    later = DatepickerEntry(date=date(2025, 1, 4), draw_number=4882)
    return {(2024, 12): [later], (2025, 1): [later, earlier, earlier]}
