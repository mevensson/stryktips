# ADR 0004: Report Prediction Quality gaps before rounding

[ADR 0005](0005-adaptive-prediction-quality-bins.md) replaces the fixed widths retained here and extends the summary.

Keep [ADR 0002](0002-probability-bucket-report.md)'s fixed-width bins and counting rules, but replace its match-only summary with separate counts of Eligible Matches, Excluded Matches and predictions. Pool the Period before computing statistics. With no predictions, show only the counts: there is no measured error to report.

Label each populated row with its range, prediction count, mean predicted probability, observed frequency and signed gap. For `n` predictions and `h` observed occurrences, the gap in percentage points is `100 × (h − sum of probabilities) / n`. The denominator is `n` even when multiple predictions come from one Match.

Show the prediction-count-weighted mean absolute gap and the largest absolute gap. Weighting gives each prediction equal influence, so a sparse bin does not count as much as a crowded one. Round percentages and percentage points to one decimal only for display: subtracting rounded percentages can distort both the gap and the summaries.
