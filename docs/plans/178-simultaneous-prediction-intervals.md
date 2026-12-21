# Plan for #178: simultaneous prediction intervals

[Issue #178](https://github.com/mevensson/stryktips/issues/178) adds inference
to the Prediction Quality report. Keep the forecast-only partition from
[ADR 0005](../adr/0005-adaptive-prediction-quality-bins.md). The same procedure
applies whether the requested precision was met, relaxed, or limited by the grid.

## 1. Start with a failing recorded report

Start from green unit tests. Update `DRAWS_4881_TO_4884_REPORT` in
`tests/e2e/report_support.py` and run the existing journey in
`tests/e2e/test_cli_report_end_draw.py` with the shared `svenska_spel` fixture.
Confirm it fails on the missing interval column, marker explanation and
`Significant bins: 0 of 5`. Keep the request sequence and existing statistics.

These expectations were calculated independently from `draw_4881.json` through
`draw_4884.json`: take full-time scores, normalize reciprocal `startOdds` as
rational numbers, and use the existing default partition. For each range,
multiply the 47 factors `(1 − q) + q x`, where `q` is the probability of a
Match result in that range. Sum coefficients in ascending degree through the
first crossings of 1/200 and 199/200.

| Range | Predictions | Hits | Inclusive hit counts | Corrected 95% prediction interval |
|---|---:|---:|---:|---:|
| 0–22% | 32 | 4 | 1–11 | 3.1%–34.4% |
| 22–30% | 50 | 16 | 6–20 | 12.0%–40.0% |
| 30–41% | 21 | 9 | 4–11 | 19.0%–52.4% |
| 41–57% | 21 | 9 | 4–16 | 19.0%–76.2% |
| 57–100% | 17 | 9 | 6–16 | 35.3%–94.1% |

## 2. Build the behavior through the aggregate formatter

Follow `tdd-workflow` for each step below: add one failing
`format_aggregate_report` unit test, make the unit suite green, then review
and refactor. Use `make_draw` and `make_match`. For small examples, enumerate
home/draw/away combinations, weight each by the product of its probabilities
and group by hit count. Keep the expected results independent of production
helpers.

Before changing the layout, preserve existing assertions in `tests/unit/test_report.py`
by identifying rows from their range field (a `95%` header also contains `%`)
and selecting Z and Fit by column. Update affected literal unit expectations
in that file and `tests/unit/test_cli_behavior.py` in the red step that
introduces each output change.

1. **Guaranteed frequency.** One Match with probabilities `(0.332, 0.333, 0.335)`
   puts all three outcomes in one grid cell. Expect one guaranteed hit out
   of three, `33.3%–33.3%`, with Z and Fit still `N/A`.
2. **Unequal probabilities and shared outcomes.** For `(0.055, 0.055, 0.890)`
   and `(0.055, 0.445, 0.50)`, the lowest bin has three predictions but only
   two chances to hit. The nine outcome pairs give masses `0.84105`, `0.15290`
   and `0.00605` for 0, 1, 2 hits. With four bins expect `0.0%–33.3%`.
   The two-hit probability is just below the `0.00625` tail budget. Averaging
   the two Match probabilities or treating all three predictions as independent
   would push the upper endpoint to two hits.
3. **Correction and equality.** Compare a single Match `(0.01, 0.495, 0.495)`
   with `(0.01, 0.39, 0.60)`. The 1% outcome's upper count changes from 0
   at two bins to 1 at three. At two bins use `(0.0125, 0.49375, 0.49375)`
   to check that a CDF exactly equal to the upper threshold qualifies.
4. **Inclusive endpoints and flags.** Exercise hits at each distinct endpoint
   in separate iterations. Then realize the rare 1% outcome in the two-bin
   example: the first bin is above `[0, 0]`, the second below `[1, 1]`.
   Expect two `*` markers and `Significant bins: 2 of 2`. Switch only the
   result to a common outcome and expect zero markers and `0 of 2`.
5. **Rounding.** Combine one realized `(0.00001, 0.499995, 0.499995)` home win
   with 2,000 `(0, 0.5, 0.5)` Matches ending in draws. In the lowest bin,
   1/2,001 and the upper endpoint 0 both print as `0.0%`. Require the star.
   Keep the existing counts-only cases for no Eligible Matches.

## 3. Implementation details for the green steps

- In `stryktips/report.py`, retain the early return and `select_partition`
  call. Extend `_count_hits` to assign all three probabilities with the same
  `bisect_right` over interior cuts, including 100% in the final bin. Count
  the realized outcome once. Sum each Match's probabilities per occupied bin
  before contributing one Bernoulli trial. Keep `Bin.count` as the frequency
  denominator. Leave candidate generation and Odds normalization unchanged.
- For each selected bin, start with mass 1 at zero hits. For each independent
  Match update in descending count order:
  `new[j] = (1 − q) old[j] + q old[j − 1]`, treating missing terms as zero.
  Skip `q = 0` and shift the support for guaranteed hits. Treat all three
  outcomes together as certain even for rounded thirds. For exact arithmetic,
  write `q = a/b`, update integer weights with multipliers `b − a` and `a`,
  and track the common denominator. This takes quadratic updates and linear
  storage in the number of uncertain Matches per bin.
- Set `k = len(bins)` and `t = 1/(40k)`. Take the first counts with cumulative
  mass `≥ t` and `≥ 1 − t` by integer cross multiplication. Each excluded tail
  has probability at most `t`, so the union bound gives at most `2kt = 5%`
  probability of any miss under the model, even with dependent bins.
  `--sigma` affects the selected partition only.
- Keep both integer endpoints on `_BucketRow`. Use one predicate
  `observed < low or observed > high` for the trailing `*` and the summary.
  Append `Corrected 95% prediction interval` after Fit, formatting each
  endpoint as `100 × count / Bin.count` to one decimal place. Explain
  `*` as an observed hit count outside the inclusive interval and always
  print the significant count out of `k` for populated reports.

## 4. Finish the implementation PR

Refresh remaining literal reports in `tests/e2e/report_support.py`. Update
`README.md` examples and `CONTEXT.md` definitions to explain the marker,
the frequency denominator and at least 95% coverage across all displayed bins
under the Odds model. Distinguish this guarantee from the sizing target.

Run in `nix develop`:

```sh
pytest tests/unit --cov=stryktips --cov-branch --cov-report=term-missing --cov-fail-under=100
pytest tests/e2e
ruff format --check .
ruff check .
mypy .
```
