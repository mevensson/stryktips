"""Unit tests for domain models."""

from stryktips.models import Match


def test_match_defaults_odds_and_outcome_probability_to_none():
    match = Match(
        event_number=1,
        home_team="Home",
        away_team="Away",
        home_score=None,
        away_score=None,
    )

    assert (match.odds, match.outcome_probability) == (None, None)
