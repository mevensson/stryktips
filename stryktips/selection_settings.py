"""Defaults and validation for System selection settings."""

from decimal import Decimal

DEFAULT_MAX_ROWS = None
DEFAULT_MIN_ROW_DIFFERENCE = 3
_MATCH_COUNT = 13


def validate_minimum(minimum: Decimal) -> None:
    if not minimum.is_finite() or minimum < 0:
        raise ValueError("minimum must be finite and nonnegative")


def validate_max_rows(max_rows: int | None) -> None:
    if max_rows is not None and (not isinstance(max_rows, int) or max_rows < 1):
        raise ValueError("max_rows must be a positive integer")


def validate_min_row_difference(min_row_difference: int) -> None:
    if not isinstance(min_row_difference, int) or not (
        1 <= min_row_difference <= _MATCH_COUNT
    ):
        raise ValueError("min_row_difference must be an integer between 1 and 13")
