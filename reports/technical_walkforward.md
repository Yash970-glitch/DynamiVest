# Technical forecaster: walk-forward validation

Generated 2026-10-27. Universe: 2072 NSE equity (EQ series) stocks with at least 200 clean daily candles.
Target: 21-trading-day forward log return. Test dates every 21 trading days (no overlapping labels);
each model is trained only on labels that had realised before its test date.

Validation (model selection): 2022-10-24 to 2024-09-27
Holdout (reported once): 2024-10-22 to 2026-09-09

Selected: boosted model, feature set `all_technical` (z_r5, z_r21, z_r63, z_r126, z_mom_12_1, z_vol21, z_vol63, z_vol_ratio, z_rsi14, z_dist_ema50, z_dist_ema200, z_drawdown_252, z_volume_ratio, z_gbm_drift), regularisation 10, band factor 0.8145.

## Holdout (out-of-sample)

| Model | Hit rate | IC mean | IC t | Top-bottom decile (21d) | MAE | 80% band coverage | Pinball |
|---|---|---|---|---|---|---|---|
| model | 42.7% | 0.076 | 4.14 | 2.28% | 9.65% | 78.9% | 3.114 |
| gbm_baseline | 50.0% | 0.056 | 2.41 | 1.89% | 9.54% | 73.1% | 3.105 |
| zero_return | 0.1% | n/a | n/a | n/a | 9.35% | 77.7% | 3.079 |

## Full test period

| Model | Hit rate | IC mean | IC t | Top-bottom decile (21d) | MAE | 80% band coverage | Pinball |
|---|---|---|---|---|---|---|---|
| model | 48.9% | 0.074 | 6.22 | 2.69% | 9.56% | 79.4% | 3.117 |
| gbm_baseline | 51.0% | 0.028 | 2.05 | 1.28% | 9.59% | 73.9% | 3.136 |
| zero_return | 0.2% | n/a | n/a | n/a | 9.43% | 76.8% | 3.144 |

## Validation candidates

| Model | Feature set | Alpha / L2 | Pinball | IC mean | Hit rate | Coverage |
|---|---|---|---|---|---|---|
| ridge | all_technical | 10 | 3.182 | 0.048 | 53.3% | 87.0% |
| ridge | all_technical | 1000 | 3.182 | 0.045 | 53.2% | 87.0% |
| ridge | all_technical | 100000 | 3.182 | 0.036 | 53.1% | 87.0% |
| ridge | long_horizon | 10 | 3.184 | 0.016 | 53.0% | 87.0% |
| ridge | long_horizon | 1000 | 3.184 | 0.016 | 53.0% | 87.0% |
| ridge | long_horizon | 100000 | 3.183 | 0.025 | 53.1% | 87.0% |
| ridge | drift_only | 10 | 3.183 | -0.001 | 52.7% | 87.1% |
| ridge | drift_only | 1000 | 3.183 | -0.001 | 52.7% | 87.1% |
| ridge | drift_only | 100000 | 3.183 | -0.001 | 52.6% | 87.1% |
| ridge | short_reversal | 10 | 3.183 | 0.012 | 53.0% | 87.0% |
| ridge | short_reversal | 1000 | 3.183 | 0.012 | 53.0% | 87.0% |
| ridge | short_reversal | 100000 | 3.183 | 0.003 | 52.7% | 87.1% |
| boosted | all_technical | 1 | 3.171 | 0.071 | 54.7% | 87.0% |
| boosted | all_technical | 10 | 3.170 | 0.072 | 54.8% | 87.0% |

Hit rate for `zero_return` is near zero by construction (a zero forecast has no sign).
IC t-statistics below 2 mean ranking skill is not distinguishable from noise.
