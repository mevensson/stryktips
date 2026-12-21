import argparse
import sys
from datetime import date
from decimal import Decimal, InvalidOperation

from requests import RequestException

from stryktips.api import (
    fetch_draw as api_fetch_draw,
)
from stryktips.api import (
    fetch_draws_by_month as api_fetch_month_entries,
)
from stryktips.collection import collect_period
from stryktips.dependencies import (
    Clock,
    Dependencies,
    Diagnostic,
    FetchDraw,
    FetchMonthEntries,
)
from stryktips.display import format_header, format_matches
from stryktips.models import Draw
from stryktips.months import MAX_SCAN_MONTHS
from stryktips.report import format_aggregate_report
from stryktips.resolution import (
    DrawByDate,
    DrawByNumber,
    DrawByWeek,
    DrawSelector,
    resolve_draw,
    resolve_end,
)
from stryktips.resolver import DrawNotFound

_START_BOUND_FLAGS = ("--start-draw", "--start-date", "--start-week")
_END_BOUND_FLAGS = ("--end-draw", "--end-date", "--end-week")


class _ParsedArgs(argparse.Namespace):
    command: str
    draw: int | None
    date: str | None
    week: str | None
    start_draw: int | None
    start_date: str | None
    start_week: str | None
    end_draw: int | None
    end_date: str | None
    end_week: str | None
    sigma: Decimal | None


def create_dependencies(
    *,
    fetch_draw: FetchDraw | None = None,
    fetch_month_entries: FetchMonthEntries | None = None,
    clock: Clock | None = None,
    diagnostic: Diagnostic | None = None,
) -> Dependencies:
    """Compose the dependencies, applying any overrides.

    ``main`` calls this with no arguments. Any keyword left out falls back to
    the concrete production collaborator, resolved at call time so a caller can
    override exactly the seam it needs.
    """
    return Dependencies(
        fetch_draw=api_fetch_draw if fetch_draw is None else fetch_draw,
        fetch_month_entries=(
            api_fetch_month_entries
            if fetch_month_entries is None
            else fetch_month_entries
        ),
        clock=date.today if clock is None else clock,
        diagnostic=_diagnostic_to_stderr if diagnostic is None else diagnostic,
    )


def main(argv: list[str] | None = None) -> int:
    """Main entry point for the CLI."""
    args = _parse_args(argv)
    try:
        return _run(args, create_dependencies())
    except DrawNotFound as e:
        return _report_draw_not_found(e)
    except (ValueError, RequestException) as e:
        return _report_error(e)


def _parse_args(argv: list[str] | None) -> _ParsedArgs:
    parser = create_parser()
    if (end_bound := _end_bound_without_start(argv)) is not None:
        parser.error(
            f"{end_bound} requires --start-draw, --start-date, or --start-week"
        )
    args = parser.parse_args(argv, namespace=_ParsedArgs())
    if args.command == "check-odds":
        _validate_report_args(parser, args)
    return args


def create_parser() -> argparse.ArgumentParser:
    """Create and return the argument parser for the stryktips CLI."""
    parser = argparse.ArgumentParser(
        prog="stryktips.py",
        description="Stryktips command line interface.",
        allow_abbrev=False,
    )
    parser.set_defaults(
        draw=None,
        date=None,
        week=None,
        start_draw=None,
        start_date=None,
        start_week=None,
        end_draw=None,
        end_date=None,
        end_week=None,
        sigma=None,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser(
        "fetch", help="Display a single Draw", allow_abbrev=False
    )
    _add_display_arguments(fetch.add_mutually_exclusive_group(required=True))
    report = commands.add_parser(
        "check-odds",
        help="Report Prediction Quality",
        allow_abbrev=False,
        description=(
            "Report Prediction Quality. Without an end bound, use the latest Draw "
            "on or before today."
        ),
    )
    _add_start_arguments(report.add_mutually_exclusive_group(required=True))
    _add_end_arguments(report)
    report.add_argument(
        "--sigma",
        type=_parse_sigma,
        help="Report bin precision as a positive finite decimal (default: 2.0)",
    )
    return parser


def _add_display_arguments(group: argparse._MutuallyExclusiveGroup) -> None:
    """Add the single-draw ``--draw``/``--date``/``--week`` options."""
    group.add_argument(
        "--draw",
        type=int,
        help="Draw number for Stryktipset data",
    )
    group.add_argument(
        "--date",
        type=str,
        help="Calendar date (YYYY-MM-DD); select the first Draw on or after this date",
    )
    group.add_argument(
        "--week",
        type=_parse_week,
        help="ISO week (YYYY.WW[.N]) of the draw; N is a one-based index (default: 1)",
    )


def _add_start_arguments(group: argparse._MutuallyExclusiveGroup) -> None:
    """Add the report-start ``--start-*`` options to the shared exclusive group."""
    group.add_argument(
        "--start-draw",
        type=int,
        help="Start draw number for the prediction-quality report",
    )
    group.add_argument(
        "--start-date",
        type=str,
        help="Calendar date (YYYY-MM-DD) of the report start draw",
    )
    group.add_argument(
        "--start-week",
        type=_parse_week,
        help=(
            "ISO week (YYYY.WW[.N]) of the report start draw; "
            "N is a one-based index (default: 1)"
        ),
    )


def _add_end_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the separately accepted report-end ``--end-*`` options."""
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--end-draw",
        type=int,
        help="End draw number for the prediction-quality report",
    )
    group.add_argument(
        "--end-date",
        type=str,
        help="Calendar date (YYYY-MM-DD) of the report end draw",
    )
    group.add_argument(
        "--end-week",
        type=_parse_week,
        help=(
            "ISO week (YYYY.WW[.N]) of the report end draw; "
            "N is a one-based index (default: latest Draw on or before "
            "the week's Sunday or today, whichever is earlier)"
        ),
    )


def _parse_sigma(value: str) -> Decimal:
    try:
        sigma = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(
            "sigma must be a positive finite decimal"
        ) from None
    if not sigma.is_finite() or sigma <= 0:
        raise argparse.ArgumentTypeError("sigma must be a positive finite decimal")
    return sigma


def _parse_week(value: str) -> str:
    try:
        DrawByWeek(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None
    return value


def _end_bound_without_start(argv: list[str] | None) -> str | None:
    """Return the --end-* flag given without any --start-* bound, else None."""
    flags = sys.argv[1:] if argv is None else argv
    if not flags or flags[0] != "check-odds":
        return None
    normalized = {token.split("=", 1)[0] for token in flags}
    if not any(flag in normalized for flag in _START_BOUND_FLAGS):
        return next((flag for flag in _END_BOUND_FLAGS if flag in normalized), None)
    return None


def _validate_report_args(parser: argparse.ArgumentParser, args: _ParsedArgs) -> None:
    if (
        args.end_draw is not None
        and args.start_draw is not None
        and args.start_draw > args.end_draw
    ):
        parser.error("--start-draw must not be greater than --end-draw")


def _run(args: _ParsedArgs, dependencies: Dependencies) -> int:
    if args.command == "fetch":
        _display_draw(_display_selector(args), dependencies)
    else:
        _run_report(
            _start_selector(args), _end_selector(args), args.sigma, dependencies
        )
    return 0


def _display_draw(selector: DrawSelector, dependencies: Dependencies) -> None:
    draw_number = resolve_draw(selector, dependencies)
    draw = dependencies.fetch_draw(draw_number)
    header = format_header(draw)
    lines = format_matches(draw.matches)
    joined = "\n".join([header, *lines])
    print(joined)  # noqa: T201


def _run_report(
    start_selector: DrawSelector,
    end_selector: DrawSelector | None,
    sigma: Decimal | None,
    dependencies: Dependencies,
) -> None:
    draws = _prepare_report(start_selector, end_selector, dependencies)
    report = (
        format_aggregate_report(draws)
        if sigma is None
        else format_aggregate_report(draws, sigma)
    )
    print(report)  # noqa: T201


def _prepare_report(
    start_selector: DrawSelector,
    end_selector: DrawSelector | None,
    dependencies: Dependencies,
) -> list[Draw]:
    start = resolve_draw(start_selector, dependencies)
    end = resolve_end(end_selector, dependencies)
    if start <= end:
        return collect_period(start, end, dependencies)
    if end_selector is not None:
        raise ValueError(
            f"--start bound resolved to draw {start}, which must not be"
            f" greater than --end bound (draw {end})"
        )
    return []


def _start_selector(args: _ParsedArgs) -> DrawSelector:
    """Build the report start selector from parsed arguments."""
    selector = _forward_selector(args.start_draw, args.start_date, args.start_week)
    if selector is None:
        raise ValueError("No start selector given")  # pragma: no cover
    return selector


def _end_selector(args: _ParsedArgs) -> DrawSelector | None:
    """Build the report end selector, honouring date, week, then draw order."""
    if args.end_date is not None:
        return DrawByDate(args.end_date)
    if args.end_week is not None:
        return DrawByWeek(args.end_week)
    if args.end_draw is not None:
        return DrawByNumber(args.end_draw)
    return None


def _display_selector(args: _ParsedArgs) -> DrawSelector:
    """Build the single-Draw selector from parsed arguments."""
    selector = _forward_selector(args.draw, args.date, args.week)
    if selector is None:
        # The exclusive group requires a display selector.
        raise ValueError("No display selector given")  # pragma: no cover
    return selector


def _forward_selector(
    draw_number: int | None, date_text: str | None, week_text: str | None
) -> DrawSelector | None:
    if draw_number is not None:
        return DrawByNumber(draw_number)
    if date_text is not None:
        return DrawByDate(date_text)
    if week_text is not None:
        return DrawByWeek(week_text)
    return None  # pragma: no cover - both callers require a selector


def _diagnostic_to_stderr(message: str) -> None:
    """Write a diagnostic message to stderr."""
    print(message, file=sys.stderr)  # noqa: T201


def _report_draw_not_found(exc: DrawNotFound) -> int:
    print(  # noqa: T201
        f"No draw found within {MAX_SCAN_MONTHS} months of {exc.value}",
        file=sys.stderr,
    )
    return 1


def _report_error(exc: Exception) -> int:
    print(exc, file=sys.stderr)  # noqa: T201
    return 1
