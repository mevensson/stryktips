# ADR 0006: Trust successful Svenska Spel responses

We rely on the following assumptions about Svenska Spel data to keep lookup,
collection and Odds handling simple. These are project assumptions; Svenska
Spel may change its responses.

- Forward date lookup expects entries within a monthly datepicker response
  in chronological order. This also applies to the fallback for a drawless
  week. Week indexing still sorts and deduplicates entries across responses.
- Draw numbers are non-null integers and increase chronologically.
- Datepicker data stays consistent during a CLI invocation. Once a Period end
  is resolved, the monthly walk will encounter a Draw at or above that bound,
  even if the bound itself falls in a numbering gap.
- When `startOdds` are supplied, their values are valid finite decimal Odds.

We continue to handle missing Odds, empty months, overlapping responses,
missing Draws and HTTP errors. In particular, fetching an individual Draw
can return 404 even when the datepicker lists it.

We accept that a violation could produce an incorrect lookup, an unbounded
scan or a parsing failure. If a recorded response, API documentation or a
production incident contradicts an assumption, revisit it and add a regression
test for the observed behavior.
