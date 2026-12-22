# ADR 0007: Cap estimated prizes at the available PrizeTier pool

The old model divided each tier's money by the expected number of winning
public Rows. When that number fell below one, the estimate exceeded all the
money in the tier. For Draw 4979, `22X1221222221` would have earned an estimated
1.96 billion kr for 13 correct from a modeled pool of 4.81 million kr. A warning
left these payments in the forecast and could change which Rows qualified.

## Decision

For each possible result, compute the public hit fraction `f` for each exact
PrizeTier under [ADR 0001](0001-independent-match-probabilities.md). With
sales `S` in kronor from `currentNetSale` and tier share `t` (25%, 12%, 15%,
40% for 10, 11, 12, 13 correct respectively), a 1 kr Row pays:

1. If `f = 0`, the estimate is unavailable.
2. Otherwise take `min(0.65 × t / f, S × 0.65 × t)` kr.
3. Pay zero below 15 kr and the full capped amount from 15 kr inclusive.

Use the same payment for the actual result comparison and all forecasts.
Only a reduction in payment warrants a cap marker. Equality with the pool
leaves the estimate unchanged. Apply the cap before probability weighting
and round only for display. Expected Profit from 10–12 still deducts the
1 kr stake once. A reduction confined to 13 changes RowValuation without
affecting qualification or rank.

Missing sales leave the cap unknown: omit selection and show unavailable
estimates alongside the published data. Known zero sales give empty pools.
Assuming a typical turnover or falling back to uncapped estimates would
make replays silently depend on a different model.

## Consequences and alternatives

Finalized historical sales can introduce hindsight bias: a player choosing
Rows before close would only see accumulating sales. For an open Draw the
pool can grow, changing which prizes reach 15 kr and which Rows qualify.
Scores and published amounts and winner counts remain separate from forecasts.

Dropping above-pool payments entirely would discard possible winnings.
The cap bounds each payment but cannot predict how many other Rows win.
If `N` other Rows win, an additional winning Row receives a share `1/(N+1)`.
The mean of that share depends on the distribution of `N`; its mean count
alone is insufficient. We neither fit that distribution nor simulate splitting
the pool among several additional winners. Jackpots, guarantees and
redistribution can also change the actual funds available. Published prizes
and winner counts remain the historical benchmark.
