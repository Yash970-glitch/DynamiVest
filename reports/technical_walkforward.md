# Technical forecaster: walk-forward validation

Generated 2026-10-14. Universe: 483 Nifty 500 stocks with at least 200 clean daily candles.
Target: 21-trading-day forward log return. Test dates every 21 trading days (no overlapping labels);
each model is trained only on labels that had realised before its test date.

Validation (model selection): 2022-10-28 to 2024-08-09
Holdout (reported once): 2024-09-10 to 2026-07-29

Selected: feature set `drift_only` (z_gbm_drift), ridge alpha 1000, band factor 0.9276.

## Holdout (out-of-sample)

| Model | Hit rate | IC mean | IC t | Top-bottom decile (21d) | MAE | 80% band coverage | Pinball |
|---|---|---|---|---|---|---|---|
| model | 48.1% | 0.015 | 0.55 | 0.31% | 7.81% | 79.4% | 2.512 |
| gbm_baseline | 49.0% | 0.017 | 0.64 | 0.24% | 7.86% | 73.0% | 2.542 |
| zero_return | 0.1% | n/a | n/a | n/a | 7.56% | 78.5% | 2.457 |

## Full test period

| Model | Hit rate | IC mean | IC t | Top-bottom decile (21d) | MAE | 80% band coverage | Pinball |
|---|---|---|---|---|---|---|---|
| model | 54.0% | 0.022 | 1.24 | 0.95% | 7.78% | 79.7% | 2.528 |
| gbm_baseline | 52.5% | 0.024 | 1.32 | 0.83% | 7.87% | 73.6% | 2.550 |
| zero_return | 0.1% | n/a | n/a | n/a | 7.76% | 77.0% | 2.552 |

## Validation candidates

| Feature set | Alpha | Pinball | IC mean | Hit rate | Coverage |
|---|---|---|---|---|---|
| all_technical | 10 | 2.568 | -0.002 | 59.8% | 82.4% |
| all_technical | 1000 | 2.564 | 0.001 | 60.1% | 82.4% |
| all_technical | 100000 | 2.556 | 0.016 | 61.4% | 82.6% |
| long_horizon | 10 | 2.561 | 0.007 | 60.1% | 82.5% |
| long_horizon | 1000 | 2.561 | 0.008 | 60.3% | 82.6% |
| long_horizon | 100000 | 2.556 | 0.026 | 61.5% | 82.7% |
| drift_only | 10 | 2.555 | 0.030 | 60.7% | 82.8% |
| drift_only | 1000 | 2.555 | 0.030 | 60.7% | 82.8% |
| drift_only | 100000 | 2.556 | 0.030 | 61.6% | 82.7% |
| short_reversal | 10 | 2.557 | -0.000 | 60.7% | 82.6% |
| short_reversal | 1000 | 2.557 | -0.001 | 60.9% | 82.6% |
| short_reversal | 100000 | 2.556 | 0.015 | 61.5% | 82.7% |

Hit rate for `zero_return` is near zero by construction (a zero forecast has no sign).
IC t-statistics below 2 mean ranking skill is not distinguishable from noise.
