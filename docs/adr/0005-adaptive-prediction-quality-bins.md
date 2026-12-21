# ADR 0005: Choose Prediction Quality bins by precision

Fixed widths hide differences where predictions cluster and leave sparse tails. This supersedes [ADR 0002](0002-probability-bucket-report.md)'s fixed widths and original layout and the fixed widths retained by [ADR 0004](0004-precise-prediction-quality-report.md). Keep the population, counting rules, lower-inclusive boundaries (including 100% in the final bin), and calculations before rounding.

Choose one partition of 0–100% from the Period's forecasts and Match membership alone. For each populated whole-percentage range, sum each Match's probabilities in the range into `q`. Mutually exclusive outcomes give hit-count variance `Σ q(1 − q)` under [Match independence](0001-independent-match-probabilities.md). Divide its square root by the prediction count to get the standard deviation of observed frequency.

Maximize the number of bins whose mean lies at least the target number of standard deviations from both edges, including equality. Zero variance imposes no constraint. If fewer than five bins meet the target, keep five populated bins or the maximum the grid supports below five. This preserves detail for short Periods.

For that count, maximize the weakest constraining Fit, then minimize squared deviations from equal prediction counts, then choose the earliest boundary sequence. Optimize balance separately because a later bin can limit Fit equally for prefixes with different Fits.

Alongside the counts, show the bin count, target (default 2σ), achieved precision and any shortfall or grid limitation. Retain all rows with signed gaps, Z and Fit and both gap summaries. With no Eligible Matches show counts alone.
