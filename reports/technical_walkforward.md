# Technical forecaster: walk-forward validation

Generated 2026-12-10. Universe: 2072 NSE equity (EQ series) stocks with at least 200 clean daily candles.
Target: 21-trading-day forward log return. Test dates every 21 trading days (no overlapping labels);
each model is trained only on labels that had realised before its test date.

Validation (model selection): 2022-10-24 to 2024-09-27
Holdout (reported once): 2024-10-22 to 2026-09-09

Selected: ensemble model, feature set `tech_and_fundamental` (z_r5, z_r21, z_r63, z_r126, z_mom_12_1, z_vol21, z_vol63, z_vol_ratio, z_rsi14, z_dist_ema50, z_dist_ema200, z_drawdown_252, z_volume_ratio, z_gbm_drift, z_r10, z_sharpe_21, z_sharpe_63, z_down_vol_21, z_up_days_21, z_dist_ema20, z_hl_range_21, z_close_pos_21, z_turnover_log, z_amihud_21, z_sec_r21, z_sec_r63, z_roe, z_roce, z_ebitda_margin, z_pat_margin, z_rev_yoy, z_pat_yoy, z_de, z_cfo_pat, z_earn_yld, z_fcf_yld, z_div_yld, z_pb), regularisation 10, band factor 0.8289.

## Holdout (out-of-sample)

| Model | Hit rate | IC mean | IC t | Top-bottom decile (21d) | MAE | 80% band coverage | Pinball |
|---|---|---|---|---|---|---|---|
| model | 48.7% | 0.081 | 3.80 | 3.68% | 9.64% | 80.1% | 3.095 |
| gbm_baseline | 50.0% | 0.056 | 2.41 | 1.89% | 9.54% | 73.1% | 3.104 |
| zero_return | 0.1% | n/a | n/a | n/a | 9.34% | 77.7% | 3.078 |

## Full test period

| Model | Hit rate | IC mean | IC t | Top-bottom decile (21d) | MAE | 80% band coverage | Pinball |
|---|---|---|---|---|---|---|---|
| model | 51.6% | 0.084 | 6.22 | 4.47% | 9.64% | 80.0% | 3.114 |
| gbm_baseline | 51.0% | 0.028 | 2.05 | 1.28% | 9.59% | 73.9% | 3.135 |
| zero_return | 0.2% | n/a | n/a | n/a | 9.42% | 76.8% | 3.143 |

## Validation candidates

| Model | Feature set | Alpha / L2 | Pinball | IC mean | Hit rate | Coverage |
|---|---|---|---|---|---|---|
| ridge | tech_and_fundamental | 10 | 3.185 | 0.059 | 53.7% | 87.1% |
| ridge | tech_and_fundamental | 1000 | 3.184 | 0.057 | 53.6% | 87.1% |
| ridge | tech_and_fundamental | 100000 | 3.179 | 0.043 | 52.8% | 87.1% |
| ridge | rich_technical | 10 | 3.186 | 0.051 | 53.5% | 87.0% |
| ridge | rich_technical | 1000 | 3.186 | 0.051 | 53.5% | 87.0% |
| ridge | rich_technical | 100000 | 3.180 | 0.040 | 52.7% | 87.0% |
| ridge | all_technical | 10 | 3.182 | 0.048 | 53.3% | 87.0% |
| ridge | all_technical | 1000 | 3.182 | 0.044 | 53.2% | 87.0% |
| ridge | all_technical | 100000 | 3.182 | 0.036 | 53.1% | 87.0% |
| ridge | long_horizon | 10 | 3.184 | 0.016 | 53.0% | 87.0% |
| ridge | long_horizon | 1000 | 3.184 | 0.017 | 53.0% | 87.0% |
| ridge | long_horizon | 100000 | 3.183 | 0.025 | 53.1% | 87.0% |
| ridge | drift_only | 10 | 3.183 | -0.001 | 52.7% | 87.1% |
| ridge | drift_only | 1000 | 3.183 | -0.001 | 52.7% | 87.1% |
| ridge | drift_only | 100000 | 3.183 | -0.001 | 52.6% | 87.1% |
| ridge | short_reversal | 10 | 3.183 | 0.012 | 53.0% | 87.0% |
| ridge | short_reversal | 1000 | 3.183 | 0.012 | 53.0% | 87.0% |
| ridge | short_reversal | 100000 | 3.183 | 0.003 | 52.7% | 87.1% |
| boosted | all_technical | 10 | 3.193 | 0.070 | 53.7% | 86.7% |
| boosted | all_technical | 20 | 3.194 | 0.071 | 53.7% | 86.7% |
| boosted | rich_technical | 10 | 3.187 | 0.083 | 54.7% | 86.6% |
| boosted | rich_technical | 20 | 3.186 | 0.084 | 54.7% | 86.6% |
| boosted | tech_and_fundamental | 10 | 3.186 | 0.092 | 54.5% | 86.5% |
| boosted | tech_and_fundamental | 20 | 3.185 | 0.092 | 54.6% | 86.5% |
| ensemble | rich_technical | 10 | 3.188 | 0.079 | 54.4% | 86.7% |
| ensemble | rich_technical | 10 | 3.178 | 0.079 | 54.4% | 86.8% |
| ensemble | rich_technical | 20 | 3.187 | 0.080 | 54.5% | 86.8% |
| ensemble | rich_technical | 20 | 3.177 | 0.080 | 54.5% | 86.8% |
| ensemble | tech_and_fundamental | 10 | 3.185 | 0.087 | 54.4% | 86.6% |
| ensemble | tech_and_fundamental | 10 | 3.175 | 0.087 | 54.5% | 86.7% |
| ensemble | tech_and_fundamental | 20 | 3.185 | 0.089 | 54.4% | 86.6% |
| ensemble | tech_and_fundamental | 20 | 3.175 | 0.089 | 54.5% | 86.7% |

Hit rate for `zero_return` is near zero by construction (a zero forecast has no sign).
IC t-statistics below 2 mean ranking skill is not distinguishable from noise.
