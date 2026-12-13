"""CLI wording for Draw resolution diagnostics."""

from stryktips.models import DatepickerEntry
from stryktips.resolver import ResolveResult, WeekDrawIndexError


def format_week_draw_index_error(error: WeekDrawIndexError) -> str:
    options = " or ".join(
        f"--week {error.week_label}.{index}" for index in range(1, error.count + 1)
    )
    return f"Error: {error} Use {options}."


def format_empty_end_week_warning(week: str, preceding: DatepickerEntry) -> str:
    return (
        f"Warning: --end-week {week} has no draws;"
        f" using preceding draw {preceding.draw_number}"
        f" ({preceding.date.isoformat()})."
    )


def format_excessive_end_week_warning(week: str, final: DatepickerEntry) -> str:
    return (
        f"Warning: --end-week {week} exceeds the draws in the week;"
        f" using final draw {final.draw_number} ({final.date.isoformat()})."
    )


def format_forward_fallback_note(value: str, result: ResolveResult) -> str:
    return (
        f"Note: No draw found for {value},"
        f" using {result.match_date} (draw {result.draw_number})"
    )
