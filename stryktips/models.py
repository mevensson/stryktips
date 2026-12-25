from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from fractions import Fraction


@dataclass
class SvenskaFolket:
    one: Decimal
    x: Decimal
    two: Decimal


@dataclass
class Odds:
    home: Decimal
    draw: Decimal
    away: Decimal


@dataclass(frozen=True, init=False)
class OutcomeProbability:
    exact: tuple[Fraction, Fraction, Fraction]

    def __init__(
        self,
        home: Decimal | Fraction,
        draw: Decimal | Fraction,
        away: Decimal | Fraction,
    ) -> None:
        object.__setattr__(
            self, "exact", (Fraction(home), Fraction(draw), Fraction(away))
        )

    @property
    def home(self) -> Decimal:
        return _decimal_probability(self.exact[0])

    @property
    def draw(self) -> Decimal:
        return _decimal_probability(self.exact[1])

    @property
    def away(self) -> Decimal:
        return _decimal_probability(self.exact[2])


def _decimal_probability(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


@dataclass
class Match:
    event_number: int
    home_team: str
    away_team: str
    home_score: int | None
    away_score: int | None
    svenska_folket: SvenskaFolket | None = None
    odds: Odds | None = None
    outcome_probability: OutcomeProbability | None = None


@dataclass
class Draw:
    draw_number: int
    matches: list[Match]
    draw_comment: str | None = None
    reg_close_time: datetime | None = None
    sales: Decimal | None = None


@dataclass(frozen=True)
class PublishedPrize:
    amount: Decimal | None
    winners: int | None


@dataclass(frozen=True)
class DrawResult:
    prizes: dict[int, PublishedPrize]
    lottery_event_numbers: frozenset[int] = frozenset()
    lottery_picks: dict[int, "MatchOutcome | None"] = field(
        default_factory=dict, compare=False
    )


@dataclass
class DatepickerEntry:
    date: date
    draw_number: int


class MatchOutcome(Enum):
    """The realized outcome of a match: home win, draw, or away win."""

    HOME = "1"
    DRAW = "X"
    AWAY = "2"


def match_outcome(
    home_score: int | None, away_score: int | None
) -> MatchOutcome | None:
    """Classify the full-time score into a MatchOutcome, or None when unplayed."""
    if home_score is None or away_score is None:
        return None
    if home_score > away_score:
        return MatchOutcome.HOME
    if home_score < away_score:
        return MatchOutcome.AWAY
    return MatchOutcome.DRAW
