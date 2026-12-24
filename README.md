# stryktips

Use `fetch` to display a Stryktipset draw, `check-odds` to report Prediction
Quality over a period, or `check-system` to replay systems for one draw or
compare hits, payments and prizes across a period. All three commands use
data from the Svenska Spel API.

## Prerequisites

- Python 3.14+
- [requests](https://pypi.org/project/requests/)
- [NumPy](https://numpy.org/)

## Running

With Nix/direnv:

```bash
direnv allow   # or: nix develop
python stryktips.py fetch --draw 4900
python stryktips.py check-odds --start-draw 4881 --end-draw 4884
```

Without Nix:

```bash
pip install requests numpy
python stryktips.py fetch --date 2025-05-10
python stryktips.py fetch --week 2025.19
python stryktips.py check-odds --start-date 2025-05-10
```

Run `python stryktips.py --help` to list commands. Append `--help` to any
command to see its options.

After one second, each command shows its current phase if stderr is a
terminal. A spinner runs during lookup, single-Draw System calculations
and report summaries. Period collection switches to a bar once the Draw
numbers are known. Retries count only once. For System calculations over
a Period, the bar tracks processed Draws, including omissions. Redirecting stdout
still lets you watch progress while saving a report. Redirecting stderr
keeps warnings and errors in the log without progress updates.

### Migrating existing scripts

There is **no compatibility period**. Commands are required immediately, and
old invocations exit with status 2 before contacting Svenska Spel.
If the options are otherwise valid, the error on stderr tells you which
command to insert. For example, `python stryktips.py --draw 4900` reports
`insert 'fetch' before the options`.

| Before | Now |
| --- | --- |
| `python stryktips.py --draw 4900` | `python stryktips.py fetch --draw 4900` |
| `python stryktips.py --start-draw 4881 --end-draw 4884` | `python stryktips.py check-odds --start-draw 4881 --end-draw 4884` |

## Arguments

Use the full name for each long option. For example, use `--start-draw`
instead of `--start-dr`.

### `fetch`

Choose exactly one draw selector.

| Selector | Format | Selection |
| --- | --- | --- |
| `--draw` | Integer | Draw with this number |
| `--date` | `YYYY-MM-DD` | First draw on or after this date |
| `--week` | `YYYY.WW[.N]` | First draw on or after Monday; `.N` selects the N-th draw in the ISO week (1-indexed) |

### `check-system`

```bash
python stryktips.py check-system --draw 4900 --min-profit 0.50 --rows 100
```

Choose one `fetch` selector for a detailed replay or use the `check-odds`
bounds for a [period comparison](#comparing-prizes-across-a-period).
Both forms require `--min-profit` (a finite, nonnegative decimal amount in
kr per row) and `--rows` (a positive integer). You cannot mix the two forms
or use `--sigma`.

The example requests 100 distinct rows with at least 0.50 kr expected profit
each from exactly 10, 11 and 12 correct. That requires 1.50 kr expected gross
winnings after allowing for the 1 kr stake. Profit must be positive even when
`--min-profit 0` is used. The command builds two systems from the same
qualifying rows, each costing 100 kr in this example:

- **Highest-profit System** takes the rows with the highest expected profit
  from 10–12 correct.
- **Greedy System** starts empty. Each step adds the unused qualifying row
  that increases the chance of any payment from 10–13 correct the most.
  Equal increases favor higher expected profit from 10–12. Greedy selection
  has no guarantee of a global optimum.

Both strategies break remaining ties in match order with `1` before `X`
before `2`. **System Payout Probability** counts each possible result once
if at least one row pays, even if several rows pay or the payout falls short
of the stake. Unpaid hits add nothing. For example, if two rows each pay
on 4% of results by probability and overlap on 1%, the system pays with
probability 7%.

**RowValuation** shows expected gross winnings including 13 correct. A
13-correct prize can affect greedy selection but never qualification or
profit ranking. Both amounts are displayed to two decimal places. Selection
uses the amounts before display rounding.

For each possible result, the forecast multiplies the 13 outcome probabilities
derived from archived `startOdds`. It estimates each prize from `svenskaFolket`
for the entire result, including matches the row misses. Sales (`currentNetSale`)
limit the prize for each tier. Historical sales are finalized; sales on an open
draw are still accumulating. Using final sales can introduce hindsight bias,
and we cannot verify when the archived odds and public shares were available.
The actual scores and published prizes feed the separate historical comparison.

The command explains why it cannot build a system if odds or public shares
are missing, a match was unplayed or decided by lottery, or too few rows
qualify. It keeps both the requested size and the profit threshold fixed.

Capping payments for 10–12 correct can change rank or prevent qualification.
A cap affecting only 13 correct can reduce RowValuation and, if it prevents
payment, change System Payout Probability.
Missing sales prevent selection and leave estimates unavailable; known zero
sales mean empty pools. A zero public hit fraction makes that payment
unknown. If it affects 10–12 correct, the row cannot qualify. If it affects
only 13 correct, the row can qualify and its RowValuation reads `N/A`.
Greedy selection counts only known positive payments. When a selected
row has an unpriceable prize, read System Payout Probability as a lower
bound: the unknown prize might also pay.

#### Reading the replay

For each system, compare the forecast with what happened at exactly 10,
11, 12 and 13 correct. **Hit probability** counts a possible result once
per tier if any row hits it, even when the prize is zero. **Expected Rows**
counts every hit, weighted by the result's probability. Several rows can
hit the same tier, and one result can produce hits in several tiers.
The report lists all 13 picks of each matching row under its tier.

**Any payment** means at least one row paid money. To see whether that
covered the stake, check **net profit** (gross winnings minus cost).
**Return on cost** is net profit divided by cost, expressed as a percentage.
Both the forecast and historical summaries charge 1 kr per row. The 10–12
summary excludes winnings for 13 correct and still charges the full cost.

For example, on Draw 4900 above, two greedy rows had 10 correct. At 136 kr
per row, that gives 272 kr gross, 172 kr net and a 172% return on cost.
The highest-profit system had no hits and lost its 100 kr stake.

Historical winnings use the published amount per row unchanged. Adding a
hypothetical winner could have changed the split. A hit with a missing
amount or zero published winners makes its gross and dependent totals `N/A`.
If only the winner count is missing, the published amount still applies.
A confirmed zero pays zero, and a tier with no hits contributes zero even
when the prize is unknown. A known positive payment establishes **yes**
even if another hit has an unknown prize.

#### Comparing systems across a period

```bash
python stryktips.py check-system --start-draw 4900 --end-draw 4900 --min-profit 0.50 --rows 100
```

Choose one start and optionally one end using the inclusive draw, date or
indexed week bounds described under `check-odds`. Without an end, the period
runs through the latest draw dated on or before today.

For each eligible draw, both strategies use the requested row count and
profit threshold. The report lists skipped draws and explains why selection
or replay failed. Read the expected and observed counts in two ways:

- **Rows:** Count every row with exactly 10, 11, 12 or 13 correct, then
  sum the four tiers. A hit counts even if it pays nothing.
- **Draws:** Count each tier at most once per draw. Several tiers can hit
  together. Count any payment once across all tiers. In the example above,
  the greedy system has two rows with 10 correct, one draw hitting that tier
  and one paying draw. The highest-profit system has no hits.

Each expected draw count sums the individual system probabilities for
draws with a known outcome for that event. An unknown payment drops that
draw from both sides of the payment comparison. A confirmed zero
stays in the sample. The **Draws** column gives the sample size for
each event. **Omitted** includes skipped draws and, for payment, draws
with unknown payment status. A draw that remains unavailable after
collection counts once as skipped, even if it appeared in several monthly
listings. Dashes indicate an empty event sample.

Each 95% Poisson-binomial prediction interval gives the 2.5th and 97.5th
percentiles for one event count, assuming independent draws. The forecast
accounts for overlapping rows within a system. Rare events can have an
interval of 0–0 even when a hit is possible. A short run with no hits
provides little evidence about the accuracy of such forecasts.

#### Comparing winnings across a period

For each strategy, **Gross** compares expected and historical winnings in
kr for each exact tier. Each winning row earns the published amount. In
Draw 4900 the two greedy hits earn 2 × 136 = 272 kr. The highest-profit
system earns zero. Both systems cost 100 kr.

**Matched 10–13** includes all prizes. **Matched 10–12** leaves out the
top prize. Each comparison includes a draw only when both the forecast
and historical winnings are known for every tier it covers. It charges
the full stake for each included draw. Return on cost is total net profit
divided by total cost. For the greedy system above, both comparisons give
172 kr net and a 172% historical return.

Check the included and omitted draw counts before comparing totals. Dashes
mean no draws qualified for that comparison. Each strategy lists the
affected draws, tiers and reasons. For example, if a row hits 13 correct
but there are no published winners, the report omits that draw from the
13-correct and 10–13 figures. Its stake and forecast can still contribute
to 10–12. A confirmed zero or a tier with no hits contributes zero
historical winnings. When samples differ, the displayed tier amounts
may add up to a different figure from the matched total.

#### Comparing prizes across a period

For each exact tier, compare the mean estimated and published prizes in kr
per row. Both means use the same draws: each actual result with two known
amounts counts once, regardless of how many rows won. The report rounds
the means to whole kronor after averaging. For example, the
single draw above gives 110 kr estimated and 136 kr published for 10 correct.
The comparison requires no odds or system wins. Changing either selection
parameter leaves the sample unchanged.

A confirmed zero counts in the mean. Missing amounts and prizes with no
published winners are unknown. Missing sales or a zero public hit fraction
leave the estimate unavailable. These exclusions apply separately to each
tier. If only the winner count is missing, a known amount still counts.
The prize comparison counts omissions among successfully collected draws.
The System report also includes draws that could not be fetched. Each
omitted draw counts once per tier: a skipped draw takes precedence, then
an unavailable estimate, then an unknown published prize. The confirmed
zero count covers published prizes in the paired sample. If no pairs
remain, both means show `N/A`. A failed network request stops the report.

### `check-odds`

Choose exactly one start bound and at most one end bound. Both are inclusive.
If you omit the end, the report runs through the latest draw dated on or before today.

| Argument | Purpose | Format | Selection |
| --- | --- | --- | --- |
| `--start-draw` | Start | Integer | Draw with this number |
| `--start-date` | Start | `YYYY-MM-DD` | First draw on or after this date |
| `--start-week` | Start | `YYYY.WW[.N]` | Same ISO week selection as `fetch --week` |
| `--end-draw` | End | Integer | Draw number capped at the latest draw dated on or before today |
| `--end-date` | End | `YYYY-MM-DD` | Latest draw on or before this date (capped at today) |
| `--end-week` | End | `YYYY.WW[.N]` | Latest draw on or before Sunday (capped at today); `.N` selects the N-th draw in the ISO week |
| `--sigma` | Precision | Decimal | Optional positive finite target in standard deviations (default `2.0`) |

You can mix bound types. For example, `check-odds --start-week 2025.01 --end-draw 4884`
starts with an ISO week and ends with a draw number. The command
`check-odds --start-date 2025-01-04 --end-week 2025.02` combines draws 4882
and 4883 into one report.

## Behavior

- `--date` resolves the closest draw on or after the given date. The anchor
  month is searched first; if no match is found, the search advances
  month-by-month for up to 12 months.
- `--week` resolves the draw in the given ISO week (YYYY.WW[.N]): the week's
  Monday is used as the anchor and the draw dated within that ISO week
  (Monday-Sunday) is returned. An optional `.N` suffix selects the N-th draw
  dated within that week (1-indexed). The same month-by-month forward scan
  applies when no entry is found in the anchor month.
- The final supported ISO week, `9999.52`, runs from Monday, December 27
  through the last representable date, Friday, December 31. Forward week
  lookups stop there. A future `--end-week` still uses today's cutoff.
- For `--week` and `--start-week`, omitting `.N` is the same as `.1`. A week spanning two months
  considers both monthly responses before selecting, even when the first
  response already lists a draw. Overlapping entries count once by draw number;
  an excessive index exits 1 and reports the distinct available-draw count.
  With `--start-week`, the selected draw is the inclusive report start, so `.2`
  excludes the first draw of that week from the report.
- When the match is inexact (no draw on the exact date), a note is printed
  to stderr: `Note: No draw found for 2025-01-01, using 2025-01-04 (draw 4882)`.
- When no draw is found within 12 months, the program exits with code 1 and
  prints a message to stderr.
- `--start-draw`/`--end-draw` print one [prediction-quality report](#prediction-quality-report)
  for the Period. Played matches with usable `startOdds` are eligible. Played
  matches without probabilities count as excluded. Unplayed matches are ignored.
  With no eligible matches, only the counts are shown.
- `--start-draw`/`--start-date`/`--start-week` without an `--end-*` runs the report
  up to the most recent draw dated on or before today. If that defaulted end is
  before the resolved start (the start is after the most recent draw), the tool
  prints an empty report (`eligible: 0, excluded: 0, predictions: 0`) and exits 0 without fetching
  the start draw.
  Successful implicit-end resolution itself emits no diagnostic, including
  when a start after that end produces an empty report.
  Date and unindexed-week ends use that same bounded backward search with an
  optional date limit: search from the earlier of today and the limit, or from
  today when the limit is omitted.
- `--end-draw N` resolves to `min(N, latest draw number dated on or before
  today)`. It finds that latest draw using the same bounded backward search
  as the default end: up to 12 months, including today's month. A future numeric
  end therefore clamps silently to the latest available draw. For example,
  when that draw is 4884, `--end-draw 4999` resolves to 4884. If the search
  finds no draw, the tool exits 1 with an error on stderr before fetching any
  report draws.
- If `--end-draw N` is below the latest available draw, N remains the inclusive
  numeric upper bound even when no Draw numbered N exists; an exact end Draw
  is not required. For a hypothetical January 2025 datepicker containing draws
  4882 and 4884 but no 4883, with 4884 the latest draw on January 20,
  `check-odds --start-draw 4882 --end-draw 4883` includes only 4882. It succeeds without a
  warning, fetching neither the absent 4883 nor the first draw above the bound,
  4884, and stops without looking up a later month.
- A `--start-date` bound resolves to the draw on or after the given date using
  the same month-by-month forward scan as `--date` (see above). A `--end-date`
  bound resolves to the latest draw dated on or before `min(today, date)`,
  searching month-by-month backwards (up to 12 months), so a range may be given
  as e.g. `check-odds --start-date 2025-01-04 --end-date 2025-05-11`. A `--start-week` bound
  uses the same resolver as `--week` (see above).
- An unindexed `--end-week YYYY.WW` ends at the latest draw on or before
  `min(today, Sunday of that ISO week)`. It searches backward from the bound
  month for up to 12 months, so a drawless week uses a preceding draw without
  a warning. A future week uses today as the bound. Date and unindexed-week
  ends before available history fail with exit code 1 if that bounded search
  finds no preceding draw.
- Omitting the end-week index differs from explicitly supplying `.1`. For the
  historical two-draw week `2024.52`, `check-odds --start-draw 4880 --end-week 2024.52`
  includes draws 4880 and 4881, as does `--end-week 2024.52.2`;
  `--end-week 2024.52.1` includes only draw 4880. Earlier draws remain included
  subject to the report start.
  Starting at draw 4881 instead includes only that second draw with
  `--end-week 2024.52` or `2024.52.2`; `2024.52.1` resolves before the start
  and exits 1 with an ordering error before fetching any report draws.
- Week indices count distinct draws by draw number in chronological order.
  For an end week spanning a month or year boundary, both relevant monthly
  responses are considered. Unsorted entries and overlapping copies of a draw
  do not change its index, inflate the available count, or duplicate its report
  contribution.
- In the current week, an explicit end-week index selecting a draw dated on or
  before today is honored without an index warning, even if a later draw in the
  same week is also dated on or before today. For example, on 2024-12-29,
  `check-odds --start-draw 4880 --end-week 2024.52.1` includes only draw 4880 (December 26),
  although draw 4881 (December 29) is also available.
- If a current-week end index selects a draw dated after today or an index
  that is not yet available, the report ends at the latest draw on or before
  today without an index warning. This also applies when the current week has
  no draws yet: the end may resolve to a draw from a preceding week.
- A wholly future end week, with or without an explicit index, ends at the
  latest draw on or before today without an index warning. Future draws need
  not be published, and resolution does not look up future months.
- For a completed week (its Sunday is before today) containing draws, an
  excessive positive `--end-week` index uses the final draw of that week and
  prints a warning to stderr identifying the requested indexed week and the
  fallback draw and date. For example, `--end-week 2024.52.3` ends at draw 4881
  (2024-12-29) once that week is completed. The warning alone does not cause
  failure: the report exits 0. `--week` and `--start-week` still reject an
  excessive index, and zero or negative indices remain invalid.
- `--end-week` must use `YYYY.WW[.N]` with a valid ISO year/week and a positive
  index when supplied. Malformed syntax, nonexistent ISO weeks, and zero or
  negative indices are argument errors: exit code 2, an error on stderr, and no
  API requests. These inputs never trigger the end-week fallback rules.
- Sunday still belongs to the current week: an excessive end-week index clamps
  without a warning on Sunday. On the following Monday, the same week is
  completed, so that excessive index uses the completed-week warning fallback.
- If an indexed completed end week contains no draws, the report ends at the
  latest draw before that week. A warning identifies the requested indexed week
  and the fallback draw and date. This uses the bounded backward search and
  fails with exit code 1 if no preceding draw is found within 12 months.
- If a date, unindexed-week, or indexed empty completed-week end exhausts its
  backward search, the error is printed to stderr and no report draws are
  fetched. The 12-month window includes the month where the backward search
  begins; it does not scan indefinitely for older history.
- An `--end-*` flag without a `--start-*` flag is an error: the tool exits with
  code 2 and prints `--end-draw requires --start-draw, --start-date, or
  --start-week` (naming the end flag actually used) to stderr.
- An explicit `--end-draw` before the `--start-draw` is an error: the tool exits
  with code 2 and prints `--start-draw must not be greater than --end-draw` to
  stderr. This validation compares the supplied numeric values before end
  resolution or clamping.
- When the resolved start exceeds an explicitly given `--end-*` (for example
  `check-odds --start-date 2025-05-10 --end-draw 4884`, where the date resolves to a later
  draw), the tool exits with code 1 and prints `--start bound resolved to draw
  <start>, which must not be greater than --end bound (draw <end>)` to stderr
  without fetching any draw.
  This also applies when an explicit numeric end clamps below the resolved
  start, or a date/week end resolves backward to a preceding draw or is capped
  at today: resolution does not turn an explicit end into the implicit-end
  empty-report case.
- A report Period has no duration limit. The tool walks the datepicker
  month-by-month from the start draw, crossing year boundaries and drawless
  months (including datepicker 404s), to collect every existing draw within
  inclusive numeric bounds `[start, end]`. Overlapping monthly responses
  contribute each draw only once, and the whole Period is folded into one
  aggregated report without a 12-month truncation or warning.
- The Period walk stops when a monthly response contains a draw numbered
  **at least** the end bound. The end number can fall in a numbering gap:
  a draw above it ends the walk but is excluded from the report, while eligible
  draws elsewhere in that response remain included. Numeric ends are clamped
  to the latest draw on or before today, so under stable datepicker data and
  chronologically increasing draw numbers, the walk reaches a draw at or above
  the bound without requiring an exact match. The 12-month limits for resolving
  single-draw/start date or week selectors and backward end searches remain.
- When the start draw is absent (the API answers 404), the range is empty and
  the program prints an empty report (`eligible: 0, excluded: 0, predictions: 0`) and exits 0.

## Output

The header line shows the draw comment and number:

```
Stryktipset v. 2025-1 (draw 4882)
```

Each match is printed on one line:

```
1. Brighton - Arsenal | X | 16% - 24% - 60% | 4.60 - 4.00 - 1.79 | 21% - 24% - 54%
```

The pipe-separated fields are:

1. Event number, home team, away team
2. Outcome (`1`/`X`/`2` or `?` if the match hasn't been played)
3. Svenska Folket public betting percentages (1 - X - 2)
4. Decimal odds (1 - X - 2) — omitted when unavailable
5. Estimated true probabilities (1 - X - 2) — derived by removing overround; omitted when unavailable

### Prize sharing

For Draw 4900, the actual result was `22X222X1X121X`. Read each line as
the prize per row with **exactly** that many correct picks:

| Correct | Estimated (kr) | Published (kr) | Winners |
| ---: | ---: | ---: | ---: |
| 10 | 110 | 136 | 25,703 |
| 11 | 506 | 625 | 2,684 |
| 12 | 10,935 | 12,876 | 163 |
| 13 | 1,241,598 | 1,119,407 | 5 |

For each match, `check-system` uses the public percentage that picked the
actual outcome. Assuming independent picks across all 13 matches, it estimates
the fraction of public rows in each tier. For a 1 kr row, divide 65% of 1 kr
times the tier share (25%, 12%, 15%, 40% respectively) by that fraction.
The remaining 8% goes to the fund. This comparison can still run when
missing odds prevent System selection.

A zero fraction means the prize cannot be estimated. For both forecasts and
the actual result, limit each estimate to `currentNetSale × 0.65 × tier share`
before applying the minimum: below 15 kr pays zero; exactly 15 kr pays.
The [model](docs/adr/0007-cap-prizes-at-tier-pools.md) omits
carryovers, guarantees and redistribution. Published prizes reflect the actual
winners; adding a hypothetical winner could have changed the split.

The report distinguishes a published zero from an unavailable amount and
from a tier with no published winners. A draw needs 13 played matches with
public pick shares. An unplayed or lottery-decided match makes the comparison
unusable, even if Svenska Spel published a winning pick for it.

### Prediction-quality report

`--start-draw`/`--end-draw` fold the whole `[start, end]` range into a single
aggregated report. For example:

```bash
python stryktips.py check-odds --start-draw 4881 --end-draw 4884
```

```
eligible: 47, excluded: 0, predictions: 141
bins: 5, target precision: 2.00σ, achieved precision: 0.66σ
The Period cannot support five bins at the requested precision.
Showing five bins at the best achievable precision.

Range   | Predictions | Mean predicted | Observed | Gap      |     Z | Fit (σ) | Corrected 95% PI
0-22%   |          32 |          16.9% |    12.5% |  -4.4 pp | -0.70 |    0.82 | 3.1%–34.4%
22-30%  |          50 |          26.2% |    32.0% |  +5.8 pp | +1.04 |    0.69 | 12.0%–40.0%
30-41%  |          21 |          35.2% |    42.9% |  +7.6 pp | +1.13 |    0.77 | 19.0%–52.4%
41-57%  |          21 |          48.2% |    42.9% |  -5.3 pp | -0.49 |    0.66 | 19.0%–76.2%
57-100% |          17 |          64.7% |    52.9% | -11.8 pp | -1.02 |    0.67 | 35.3%–94.1%

Weighted mean absolute gap: 6.4 pp
Largest absolute gap: 11.8 pp
Significant bins: 0 of 5
* Observed frequency outside the corrected 95% prediction interval.
```

Each eligible match contributes three predictions (home win, draw, away win)
and one observed occurrence. The report fits as many populated bins as possible
across 0–100% while keeping each predicted mean the requested distance from
both edges (at least 2σ by default). Boundaries depend only on the forecasts and
which predictions belong to the same match. Each bin includes its lower bound
and excludes its upper bound, except that the last bin includes 100%.

Use `--sigma` with any `--start-*` option. A lower target can show more detail;
a higher target asks for more precision in each bin. For example, these commands
group the same 39 predictions into five and thirteen bins, respectively:

```bash
python stryktips.py check-odds --start-draw 4900 --end-draw 4900
python stryktips.py check-odds --start-draw 4900 --end-draw 4900 --sigma 0.05
```

The report compares the full decimal target with Fit calculated from the exact
probability ratios derived from Odds. Equality meets the target. A slightly
higher target can cause a shortfall even when both values display the same
two decimal places. `fetch` rejects `--sigma`.

If fewer than five bins meet the target, the report shows the best precision
possible with five bins. If the predictions occupy fewer than five distinct
one-percentage-point ranges, the report shows as many bins as those ranges
allow. A longer Period may support greater precision. With no eligible matches,
only the counts appear.

**Mean predicted** averages the probabilities in a bin. **Observed** divides
the number of outcomes that occurred by the number of predictions in that bin.
For example, 16 of the 50 predictions in the 22–30% bin came true (32.0%).

**Gap** is observed minus mean predicted, in percentage points (pp). Positive
gaps mean outcomes occurred more often than predicted. The report rounds only
for display, so the 30–41% bin shows +7.6 pp even though subtracting the
displayed percentages gives +7.7 pp.

**Z** expresses the signed gap in standard deviations (σ) of the observed
frequency under the Odds. In the 22–30% bin, the observed frequency was
1.04 standard deviations above the predicted mean.

**Fit** measures the distance from the predicted mean to the nearer bin edge
in the same units. **Achieved precision** is the smallest defined Fit.
Here the 41–57% bin limits precision to 0.66σ. Changing results alone
leaves the boundaries and Fit unchanged.

Only one outcome can occur per match. If two predictions from a match fall
in one bin, their probabilities add up to the chance of a single hit. Both
predictions still count in the denominator. The report treats separate
matches as independent. When the hit count is certain, σ is zero and both
Z and Fit display `N/A`. If all bins have certain hit counts, achieved
precision also displays `N/A`.

The **corrected 95% prediction interval (PI)** shows the range of observed
frequencies expected under the Odds. For the 22–30% bin, the interval spans
6 to 20 hits out of 50 predictions (12.0%–40.0%). The observed 16 hits fall
inside it. A guaranteed hit count gives a single frequency at both ends.

A `*` marks a **significant bin**: its hit count falls strictly below or above
the interval. Both endpoints count as inside. The report checks counts before
rounding percentages, so a marked value can look equal to an endpoint.

The Bonferroni correction accounts for inspecting all displayed bins. Under
the model, the chance that every interval covers its observed frequency is
at least 95%, even when bins share matches. Changing `--sigma` can change the
bins but leaves this report-wide coverage target at 95%.

The **weighted mean absolute gap** averages the size of each bin's gap,
weighting it by the number of predictions. The **largest absolute gap** shows
the biggest discrepancy in either direction. Here it comes from the
57–100% bin.

## Selecting one system in Python

Given a `Draw` with archived odds, public shares and sales, use
`select_system` to limit the stake or take every row the rule admits:

```python
from decimal import Decimal
from stryktips.system_selection import select_system

system = select_system(draw, Decimal("0.50"), max_rows=100)
if system is not None:
    print(f"{len(system.rows)} rows selected from {system.qualifying_count} qualifying")
```

The selector uses the same [prize model](#prize-sharing) as `check-system`.
It ignores results and published prizes. Expected profit from 10–12 must
be positive and at least the minimum before rounding. Exactly 0.50 kr
qualifies in this example. Rows are considered once, highest profit first,
breaking ties in match order with `1` before `X` before `2`.

The first qualifying row is accepted. Each later row must differ from
**every** selected row in at least `min_row_difference` matches (1–13,
default 3). The selector never replaces a row or relaxes the minimum.
It stops at `max_rows` or when it runs out of candidates. A smaller or
empty system costs 1 kr per row actually selected. Omit `max_rows` for
unlimited selection; with `min_row_difference=1` this returns every
qualifying row.

Use a finite, nonnegative `Decimal` minimum and a positive integer for
`max_rows` when supplied. Out-of-range settings raise `ValueError`.
Missing odds, public shares or sales return `None`. When the inputs are
available but no row qualifies, the returned system has an empty `rows`
tuple and `qualifying_count` is zero.

This rule is available through Python. Both `check-system` modes still
compare two systems of exactly `--rows` rows.

## Development

- **Tests:** `pytest`
- **Linting/formatting:** `ruff`
- **Type checking:** `mypy`

To run the CI coverage gate locally and report missing lines and branches in
the `stryktips` package, run:

```sh
nix develop --command pytest tests/unit --cov=stryktips --cov-branch --cov-report=term-missing --cov-fail-under=100
```

CI requires 100% unit line and branch coverage and publishes a `unit-coverage`
JSON artifact. End-to-end tests run separately.
