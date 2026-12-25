# Stryktips

A CLI tool that displays Swedish Stryktipset match data and estimates the value of betting Rows.

The CLI requires a command and full long-option names. `fetch` displays one
**Draw** selected by number, date or ISO week. `check-odds` reports **Prediction
Quality** over a **Period** with one start bound and at most one end bound.
Without an end bound, the Period ends at the latest Draw dated on or before today.
`check-system` accepts a single Draw selector or the same Period bounds.
Both forms require `--min-profit` and replay one **System** per eligible
Draw using the same report. `--max-rows` sets an optional positive upper bound per Draw.
`--min-row-difference` sets the minimum **Row Difference** (1–13, default 3).

The CLI distinguishes Draw lookup (including Period bound resolution),
Period collection and System calculations. A Period's numeric bounds can
contain gaps, so their difference does not determine the Draw count for
progress. After one second, interactive stderr shows the current phase
with a spinner for unknown totals or a bar for measurable work.

The report shows the **Hit Probability** averaged across replayed Systems
and sums expected and actual hitting Rows for each exact PrizeTier and for
the fixed 10–11, 10–12 and 10–13 totals. Each System has equal weight in the
probability average. Within each Draw, a result counts once toward the Hit
Probability for a total even if several Rows hit different PrizeTiers in
that range. Every hitting Row counts toward the Row totals, even without
a payment.

The report summarizes Expected Profit from 10–12 across the **Correct Row
Sample** with a minimum, arithmetic mean, maximum and count qualifying before
selection. Row Difference, the maximum System size and published prizes do not
affect these figures.

The report uses one **Financial Sample** for forecast and historical gross
winnings across every exact PrizeTier and all three total lines.
Forecast profit and actual profit each deduct the full matched stake from
their respective gross winnings on each total line.
The same report layout shows replay coverage, Financial Sample coverage and
Correct Row statistics for a single Draw, a Period or an empty replay.

Selection scans **Qualifying Rows** by descending **Expected Profit from 10–12** computed
in floating point. Only equal computed profits use Match order (`1`, `X`, `2`)
as a tie-breaker. Selection accepts the first Row and every
subsequent Row meeting the minimum Row Difference from all accepted Rows,
stopping at the maximum or exhaustion. Each selected Row costs 1 kr.
With no Qualifying Rows the System abstains: the Draw contributes no
hits, misses, stake or loss.
Forecasts use archived `startOdds`,
`svenskaFolket` and `currentNetSale`. Final sales can introduce hindsight
bias because sales accumulate until close. Settled Picks identify the
Correct Row and determine historical hits. Published prizes determine
historical winnings. Neither affects selection or System forecasts.
There is no compatibility period: `--draw 4900` becomes `fetch --draw 4900`,
and `--start-draw 4900` becomes `check-odds --start-draw 4900`.
When only the command is missing, the CLI suggests which command to insert
before the options and exits with status 2 without looking up any Draws.

## Language

**Draw**:
A weekly Stryktipset betting event comprising exactly 13 matches, identified by a `drawNumber`.
_Avoid_: Week, coupon

**Match**:
A single football fixture within a Draw, with home/away participants, a `svenskaFolket` distribution, and a set of Odds.
_Avoid_: Game, event

**Settled Pick**:
The `1`/`X`/`2` used to settle a Match in replay. It comes from the
full-time score for a played Match or from Svenska Spel's official
lottery pick for a lottery-decided Match, even if a score is present.
A missing required score or lottery pick leaves the Match unsettled.

**Odds**:
Decimal odds (1, X, 2) for a Match as set by a bookmaker. Currently sourced from Svenska Spel's `startOdds`.
_Avoid_: Betting line, price

**Overround**:
The bookmaker's margin baked into odds, visible as the sum of implied probabilities exceeding 100%.
_Avoid_: Juice, vig

**Row**:
A 13-element prediction vector with one 1/X/2 choice per Match.
_Avoid_: Rad, ticket, coupon

**Correct Row**:
The Row matching all 13 Settled Picks of a Draw, whether or not anyone played it.

**Correct Row Sample**:
One Expected Profit from 10–12 estimate per Draw with a Correct Row and a
computable estimate. It includes negative estimates and Draws without a
System or published winners. Each estimate is checked against the
Qualifying Row rule before rounding.

**System**:
A set of distinct Rows for the same Draw.

**Row Difference**:
The number of Matches where two Rows have different picks. A minimum Row
Difference applies to every pair of Rows in a System. At the default of 3,
a candidate differing from the first Row in five Matches and the second in
two is rejected.

**PrizeTier**:
A payout bucket for Rows achieving exactly N correct predictions (10, 11, 12, or 13).
_Avoid_: Prize pool, vinstgrupp

**Public hit fraction**:
The estimated fraction of public Rows with exactly the number of correct picks
for a PrizeTier, given a particular result. Each Match contributes the public
share of its realized pick as an independent hit probability.

**RowValuation**:
The expected gross payout for one additional Row across all four PrizeTiers (10–13 correct). Expected profit is RowValuation minus the cost of the Row.
_Avoid_: EV, expected return

**Available tier pool**:
The maximum estimated payment for a Row in a PrizeTier: sales × 65% ×
the tier share (25%, 12%, 15%, 40% for 10–13 respectively). For a positive
public hit fraction, cap the per-Row estimate at this amount, then pay zero
below 15 kr. Missing sales prevent selection and estimates; known zero sales
give empty pools. A zero hit fraction remains unpriceable.

**Expected Profit**:
RowValuation minus the cost of the Row, in kronor.

**Expected Profit from 10–12**:
The expected gross payout from exactly 10, 11 and 12 correct, less the full cost of the Row. The payout for 13 correct contributes nothing to this measure.

**Qualifying Row**:
A Row whose unrounded Expected Profit from 10–12 is positive and at least
the chosen minimum in kronor. Row Difference and the maximum System size
affect selection only; they do not change which Rows qualify.

**Hit Probability**:
The probability that at least one Row in a System has the specified number
or range of correct picks. Count each possible result once within that tier
or range even if several Rows hit. A hit can pay nothing.

**Historical gross winnings**:
The sum of published per-Row amounts for every matching Row in the included
PrizeTiers. The replay assumes unchanged prizes even though an additional
winner could change the split. A tier with no hits or a confirmed zero
payment contributes zero. A known prize is usable when the winner count is
absent. An explicit zero winner count or a missing prize leaves a hit's
winnings unresolved.

**Estimated sole-winner prize**:
The hypothetical payment for a selected Correct Row when Svenska Spel
explicitly reports zero winners for 13 correct. It is the modeled 13-correct
pool (sales in kronor × 65% × 40%), or zero if the pool is below 15 kr.
Without sales, the estimate is unavailable. It excludes jackpots, guarantees
and redistribution. The replay report may show it as a marked exception in
the Historical and Actual profit columns.

**Forecast gross winnings**:
The sum of estimated payments for a System's hitting Rows, weighted by the
probability of each possible result.

**Financial Sample**:
The replayed Systems with known forecast and replay winnings for all four
PrizeTiers, allowing an Estimated sole-winner prize for 13 correct in place of
an unresolved historical amount. The matched stake is the total cost of these
Systems.
Replayed Systems outside this sample still contribute to the hit statistics.

**svenskaFolket**:
The public betting distribution for a Match, expressed as percentages for 1, X, and 2.
_Avoid_: Public distribution, folkets rad

**Outcome Probability**:
The estimated true probability of a Match finishing as 1, X, or 2, derived from Odds by removing the Overround. Scaling all three Odds by the same positive factor preserves each Outcome Probability and its bin assignment. Prediction Quality uses the exact ratios, including for probabilities such as 1/6 that have no finite decimal representation.
_Avoid_: Odds probability

**Prediction Quality**:
How well a set of predicted probabilities matches the observed outcome frequencies.
_Avoid_: Calibration, accuracy, reliability

**Eligible Match**:
A played Match with Outcome Probabilities. It contributes three predictions (home win, draw and away win) and exactly one observed occurrence to the Prediction Quality report.
_Avoid_: Qualifying match, included match

**Excluded Match**:
A played Match without Outcome Probabilities. It counts toward the excluded total and contributes no predictions. Unplayed Matches are ignored.
_Avoid_: Dropped match, odds-less match

**Prediction**:
One Outcome Probability for one possible Match result. Several predictions from the same Match can fall in the same bin.

**Adaptive Bin**:
A populated range of **Outcome Probabilities** chosen for the whole **Period**. Boundaries fall on whole percentage points and depend on the forecasts and their **Match** membership.

**Precision Target**:
The desired minimum **Fit** across all **Adaptive Bins**. A **Period** report accepts a positive finite decimal `--sigma` (default `2.0`). Lower targets can yield more bins; higher targets demand greater precision per bin. If the target allows fewer than five bins, the report keeps five or as many as the whole-percentage grid supports. The target controls bin sizing only.

**Achieved Precision**:
The smallest defined **Fit** in the **Period**. It is `N/A` when all bins have certain hit counts.

**Signed Gap**:
The observed frequency in a bin minus its mean predicted probability, in percentage points. A positive gap means the outcomes occurred more often than predicted.

**Z-score (Z)**:
The Signed Gap expressed in standard deviations of the observed frequency under the Odds. Outcomes of one Match are mutually exclusive; separate Matches are treated as independent.

**Fit**:
The distance from a bin's mean predicted probability to its nearer boundary, in standard deviations of the observed frequency. A bin with zero variance satisfies any precision target and does not limit the weakest Fit. Its Z-score and Fit are both `N/A`.

**Corrected 95% Prediction Interval (PI)**:
The inclusive range of observed frequencies expected for an Adaptive Bin under the Odds. Each Match contributes one hit with probability equal to the sum of its Outcome Probabilities in the bin. For `k` displayed bins, take the smallest hit counts whose exact Poisson-binomial cumulative probabilities reach `0.05/(2k)` and `1 − 0.05/(2k)`. Divide both by the bin's individual prediction count. A guaranteed count gives identical endpoints.

**Simultaneous Coverage**:
The probability under the model that all displayed Prediction Intervals contain their observed frequencies. The Bonferroni correction guarantees at least 95% coverage across the Period report, even when bins are dependent. This target is independent of `--sigma`.

**Significant Bin**:
An Adaptive Bin marked `*` because its observed hit count is strictly outside the Prediction Interval's inclusive count endpoints. The report counts these bins before rounding, independently of Z and Fit.

**Weighted Mean Absolute Gap**:
The average magnitude of the Signed Gaps across the Period, weighting each bin by its prediction count.

**Largest Absolute Gap**:
The greatest magnitude of any bin's Signed Gap in the Period.

**Period**:
Draws within inclusive numeric bounds, from a start Draw through an upper draw-number bound, treated as a single statistical sample. A Period may span any duration. Gaps are allowed; the upper bound need not identify an existing Draw.
_Avoid_: Backtest, window, range
