import argparse
import sys
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import TextIO

from requests import RequestException

from stryktips.api import DrawNotFoundError
from stryktips.api import (
    fetch_draw as api_fetch_draw,
)
from stryktips.api import (
    fetch_draw_result as api_fetch_draw_result,
)
from stryktips.api import (
    fetch_draws_by_month as api_fetch_month_entries,
)
from stryktips.cli_output import CliOutput, TimerFactory
from stryktips.collection import collect_period
from stryktips.dependencies import (
    Clock,
    Dependencies,
    Diagnostic,
    FetchDraw,
    FetchDrawResult,
    FetchMonthEntries,
)
from stryktips.display import format_header, format_matches
from stryktips.models import DatepickerEntry, Draw
from stryktips.months import MAX_SCAN_MONTHS
from stryktips.period_prizes import aggregate_period_prizes
from stryktips.period_systems import PeriodSystems
from stryktips.prize_comparison import compare_prizes
from stryktips.prize_display import format_period_comparison, format_prize_comparison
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
from stryktips.selection_format import format_system_forecast
from stryktips.selection_settings import (
    DEFAULT_MAX_ROWS,
    DEFAULT_MIN_ROW_DIFFERENCE,
    validate_max_rows,
    validate_min_row_difference,
    validate_minimum,
)
from stryktips.system_report import build_system_report
from stryktips.system_selection import forecast_system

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
    min_profit: Decimal
    max_rows: int | None
    min_row_difference: int


def create_dependencies(
    *,
    fetch_draw: FetchDraw | None = None,
    fetch_month_entries: FetchMonthEntries | None = None,
    fetch_draw_result: FetchDrawResult | None = None,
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
        fetch_draw_result=(
            api_fetch_draw_result if fetch_draw_result is None else fetch_draw_result
        ),
    )


def main(
    argv: list[str] | None = None,
    *,
    progress_stream: TextIO | None = None,
    timer_factory: TimerFactory | None = None,
) -> int:
    """Main entry point for the CLI."""
    args = _parse_args(argv)
    try:
        dependencies = create_dependencies()
        stream = sys.stderr if progress_stream is None else progress_stream
        with CliOutput(
            dependencies.diagnostic,
            stream,
            sys.stdout,
            timer_factory,
            enabled=stream.isatty(),
        ) as output:
            return _run(
                args, replace(dependencies, diagnostic=output.diagnostic), output
            )
    except DrawNotFound as e:
        return _report_draw_not_found(e)
    except (ValueError, RequestException) as e:
        return _report_error(e)


def _parse_args(argv: list[str] | None) -> _ParsedArgs:
    argv = sys.argv[1:] if argv is None else argv
    parser = create_parser()
    if argv and argv[0].startswith("--"):
        if (command := _legacy_command(argv)) is not None:
            parser.error(f"insert '{command}' before the options")
    if (end_bound := _end_bound_without_start(argv)) is not None:
        parser.error(
            f"{end_bound} requires --start-draw, --start-date, or --start-week"
        )
    args = parser.parse_args(argv, namespace=_ParsedArgs())
    if args.command in ("check-odds", "check-system"):
        _validate_report_args(parser, args)
    return args


def create_parser() -> argparse.ArgumentParser:
    """Create and return the argument parser for the stryktips CLI."""
    progress_help = (
        "After one second, progress appears on terminal stderr only: "
        "a spinner for unknown totals and a progress bar for known totals."
    )
    parser = argparse.ArgumentParser(
        prog="stryktips.py",
        description="Stryktips command line interface.",
        epilog=progress_help,
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser(
        "fetch", help="Display a single Draw", epilog=progress_help, allow_abbrev=False
    )
    _add_display_arguments(fetch.add_mutually_exclusive_group(required=True))
    report = commands.add_parser(
        "check-odds",
        help="Report Prediction Quality",
        epilog=progress_help,
        allow_abbrev=False,
        description=(
            "Report Prediction Quality. Without an end bound, use the latest Draw "
            "on or before today."
        ),
    )
    _add_report_arguments(report)
    system = commands.add_parser(
        "check-system",
        help="Replay a Draw or compare System hits, payments and prizes over a Period",
        epilog=progress_help,
        allow_abbrev=False,
        description=(
            "Replay one System per Draw. Consider qualifying Rows in descending "
            "order of expected profit from 10–12 correct. Each new Row must "
            "differ from every selected Row in at least the specified number "
            "of Matches. Charge 1 kr per selected Row, even when fewer than "
            "the maximum qualify. Skip Draws with no qualifying Rows. "
            "Use a start bound for a Period and optionally an inclusive end "
            "(default: latest Draw on or before today). Compare mean estimated "
            "and published prizes per Row for each tier where both are known. "
            "The prize sample is independent of System selection. "
            "Compare expected and observed winning Rows "
            "and counts of Draws hitting each exact tier or receiving money. "
            "Draw counts have 95% Poisson-binomial prediction intervals "
            "assuming independent Draws. Unknown payments are excluded from "
            "payment counts. Period finance compares forecast and historical winnings "
            "on Draws with both amounts known for every included tier; unknown "
            "winnings are excluded. A tier with no hits has zero historical winnings. "
            "For 10–13 and 10–12, each range charges the full System cost on "
            "matched Draws. Use a single Draw for a detailed replay. "
            "Forecasts use currentNetSale to cap prizes at the "
            "available tier pool, which can reduce qualification. "
            "System Payout Probability is a lower bound when forecasts are "
            "unpriceable. "
            "Replay reports exact-tier hits, forecast and historical winnings, "
            "and gross, net and return on cost for both 10–13 and 10–12; "
            "each uses the full cost of the System. Historical winnings assume "
            "published prizes remain unchanged."
        ),
    )
    _add_system_arguments(system)
    return parser


def _add_system_arguments(system: argparse.ArgumentParser) -> None:
    group = system.add_mutually_exclusive_group(required=True)
    _add_display_arguments(group)
    _add_start_arguments(group)
    _add_end_arguments(system)
    system.add_argument(
        "--min-profit",
        required=True,
        type=_parse_min_profit,
        help="Minimum profit in kr (finite nonnegative decimal); "
        "expected profit must always be positive",
    )
    system.add_argument(
        "--max-rows",
        type=_parse_rows,
        default=DEFAULT_MAX_ROWS,
        help="Maximum number of Rows (positive integer; default: unlimited)",
    )
    system.add_argument(
        "--min-row-difference",
        type=_parse_row_difference,
        default=DEFAULT_MIN_ROW_DIFFERENCE,
        help="Minimum Row Difference between every pair "
        f"(1–13; default: {DEFAULT_MIN_ROW_DIFFERENCE})",
    )


def _add_report_arguments(parser: argparse.ArgumentParser) -> None:
    _add_start_arguments(parser.add_mutually_exclusive_group(required=True))
    _add_end_arguments(parser)
    parser.add_argument(
        "--sigma",
        type=_parse_sigma,
        help=(
            "Bin precision target in standard deviations; "
            "positive finite decimal (default: 2.0)"
        ),
    )


def _legacy_command(argv: list[str]) -> str | None:
    for command in ("fetch", "check-odds"):
        if _recognizes_legacy_command(command, argv):
            return command
    return None


def _recognizes_legacy_command(command: str, argv: list[str]) -> bool:
    parser = argparse.ArgumentParser(
        add_help=False, allow_abbrev=False, exit_on_error=False
    )
    if command == "fetch":
        _add_display_arguments(parser.add_mutually_exclusive_group(required=True))
    else:
        _add_report_arguments(parser)
    try:
        args = parser.parse_args(argv, namespace=_ParsedArgs())
        for value in (
            getattr(args, "date", None),
            getattr(args, "start_date", None),
            getattr(args, "end_date", None),
        ):
            if value is not None:
                date.fromisoformat(value)
        return command != "check-odds" or not _draw_bounds_reversed(args)
    except (argparse.ArgumentError, ValueError):
        return False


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
    """Add the report-start ``--start-*`` options."""
    group.add_argument(
        "--start-draw",
        type=int,
        help="First Draw number in the Period",
    )
    group.add_argument(
        "--start-date",
        type=str,
        help="First Draw on or after this date (YYYY-MM-DD)",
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
        help="Last Draw number in the Period",
    )
    group.add_argument(
        "--end-date",
        type=str,
        help="Last Draw on or before this date (YYYY-MM-DD), capped at today",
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


def _parse_min_profit(value: str) -> Decimal:
    try:
        profit = Decimal(value)
        validate_minimum(profit)
    except (InvalidOperation, ValueError):
        raise argparse.ArgumentTypeError(
            "min-profit must be a nonnegative finite decimal"
        ) from None
    return profit


def _parse_rows(value: str) -> int:
    try:
        rows = int(value)
        validate_max_rows(rows)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "max-rows must be a positive integer"
        ) from None
    return rows


def _parse_row_difference(value: str) -> int:
    try:
        difference = int(value)
        validate_min_row_difference(difference)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "min-row-difference must be an integer from 1 to 13"
        ) from None
    return difference


def _parse_week(value: str) -> str:
    try:
        DrawByWeek(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None
    return value


def _end_bound_without_start(argv: list[str]) -> str | None:
    """Return the --end-* flag given without any --start-* bound, else None."""
    flags = argv
    if not flags or flags[0] not in ("check-odds", "check-system"):
        return None
    normalized = {token.split("=", 1)[0] for token in flags}
    if not any(flag in normalized for flag in _START_BOUND_FLAGS):
        return next((flag for flag in _END_BOUND_FLAGS if flag in normalized), None)
    return None


def _validate_report_args(parser: argparse.ArgumentParser, args: _ParsedArgs) -> None:
    if _draw_bounds_reversed(args):
        parser.error("--start-draw must not be greater than --end-draw")


def _draw_bounds_reversed(args: _ParsedArgs) -> bool:
    return (
        args.end_draw is not None
        and args.start_draw is not None
        and args.start_draw > args.end_draw
    )


def _run(args: _ParsedArgs, dependencies: Dependencies, output: CliOutput) -> int:
    if args.command == "fetch":
        _display_draw(
            _required_selector(args.draw, args.date, args.week), dependencies, output
        )
    elif args.command == "check-odds":
        _run_report(
            _required_selector(args.start_draw, args.start_date, args.start_week),
            _selector(args.end_draw, args.end_date, args.end_week),
            args.sigma,
            dependencies,
            output,
        )
    elif (
        args.start_draw is not None
        or args.start_date is not None
        or args.start_week is not None
    ):
        _compare_period_systems(args, dependencies, output)
    else:
        _compare_draw_prizes(
            _required_selector(args.draw, args.date, args.week),
            dependencies,
            args.min_profit,
            args.max_rows,
            args.min_row_difference,
            output,
        )
    return 0


def _compare_period_systems(
    args: _ParsedArgs, dependencies: Dependencies, output: CliOutput
) -> None:
    missing: set[int] = set()
    draws = _prepare_report(
        _required_selector(args.start_draw, args.start_date, args.start_week),
        _selector(args.end_draw, args.end_date, args.end_week),
        _track_missing_draws(dependencies, missing),
        output,
        reuse_resolution_months=True,
    )
    systems = PeriodSystems(
        args.min_profit,
        args.max_rows,
        len(draws) + len(missing),
        args.min_row_difference,
    )
    period = aggregate_period_prizes(
        _count_system_draws(draws, output),
        dependencies.fetch_draw_result,
        on_comparison=systems.add,
    )
    output.report(format_period_comparison(period))
    omissions = (*period.omissions, *(f"Draw {n}: not found" for n in sorted(missing)))
    output.report(systems.format(omissions))


def _count_system_draws(draws: list[Draw], output: CliOutput) -> Iterator[Draw]:
    output.phase("System calculations")
    if draws:
        output.counts(0, len(draws))
    for completed, draw in enumerate(draws, 1):
        yield draw
        output.counts(completed, len(draws))
    output.phase("System summary")


def _track_missing_draws(dependencies: Dependencies, missing: set[int]) -> Dependencies:
    def fetch_draw(number: int) -> Draw:
        try:
            draw = dependencies.fetch_draw(number)
        except DrawNotFoundError:
            missing.add(number)
            raise
        missing.discard(number)
        return draw

    return replace(dependencies, fetch_draw=fetch_draw)


def _display_draw(
    selector: DrawSelector, dependencies: Dependencies, output: CliOutput
) -> None:
    draw_number = resolve_draw(selector, dependencies)
    draw = dependencies.fetch_draw(draw_number)
    header = format_header(draw)
    lines = format_matches(draw.matches)
    joined = "\n".join([header, *lines])
    output.report(joined)


def _compare_draw_prizes(  # noqa: PLR0913
    selector: DrawSelector,
    dependencies: Dependencies,
    minimum: Decimal,
    count: int | None,
    min_row_difference: int,
    output: CliOutput,
) -> None:
    number = resolve_draw(selector, dependencies)
    draw = dependencies.fetch_draw(number)
    result = dependencies.fetch_draw_result(number)
    comparison = compare_prizes(draw, result)
    output.report(format_prize_comparison(comparison))
    output.phase("System calculations")
    forecast = forecast_system(draw, minimum, count, min_row_difference)
    report = (
        build_system_report(forecast, comparison)
        if forecast and forecast.system.rows
        else None
    )
    output.report(format_system_forecast(report))


def _run_report(
    start_selector: DrawSelector,
    end_selector: DrawSelector | None,
    sigma: Decimal | None,
    dependencies: Dependencies,
    output: CliOutput,
) -> None:
    draws = _prepare_report(start_selector, end_selector, dependencies, output)
    output.phase("Prediction Quality")
    report = (
        format_aggregate_report(draws)
        if sigma is None
        else format_aggregate_report(draws, sigma)
    )
    output.report(report)


def _prepare_report(
    start_selector: DrawSelector,
    end_selector: DrawSelector | None,
    dependencies: Dependencies,
    output: CliOutput,
    *,
    reuse_resolution_months: bool = False,
) -> list[Draw]:
    resolution_dependencies = (
        _cache_months(dependencies) if reuse_resolution_months else dependencies
    )
    start = resolve_draw(start_selector, resolution_dependencies)
    end = resolve_end(end_selector, resolution_dependencies)
    if start <= end:
        output.phase("Period collection")
        return collect_period(start, end, dependencies, output.counts)
    if end_selector is not None:
        raise ValueError(
            f"--start bound resolved to draw {start}, which must not be"
            f" greater than --end bound (draw {end})"
        )
    return []


def _cache_months(dependencies: Dependencies) -> Dependencies:
    months: dict[tuple[int, int], list[DatepickerEntry]] = {}

    def fetch_month(year: int, month: int) -> list[DatepickerEntry]:
        key = (year, month)
        if key not in months:
            months[key] = dependencies.fetch_month_entries(year, month)
        return months[key]

    return replace(dependencies, fetch_month_entries=fetch_month)


def _required_selector(
    draw_number: int | None, date_text: str | None, week_text: str | None
) -> DrawSelector:
    selector = _selector(draw_number, date_text, week_text)
    if selector is None:
        # Both display and report-start argument groups require a selector.
        raise ValueError("No selector given")  # pragma: no cover
    return selector


def _selector(
    draw_number: int | None, date_text: str | None, week_text: str | None
) -> DrawSelector | None:
    if draw_number is not None:
        return DrawByNumber(draw_number)
    if date_text is not None:
        return DrawByDate(date_text)
    if week_text is not None:
        return DrawByWeek(week_text)
    return None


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
