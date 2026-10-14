# News event study

Generated 2026-10-14. 103097 story-company events; 24609 newly computed.
Method: Market model on [-260,-21] sessions; CAR windows car_pre_5=(-5, -1), car_0=(0, 0), car_0_1=(0, 1), car_0_5=(0, 5), car_0_20=(0, 20). Benchmark NIF500.
Observations are one per company, session and group (same-day filings share one reaction).

Columns are mean cumulative abnormal return with t-statistic; |t| below 2 is not distinguishable from noise.

## By event type

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| general | 35795 | +0.12% (t 5.0) | +0.01% (t 0.9) | +0.01% (t 0.5) | -0.04% (t -1.5) | -0.03% (t -0.7) |
| meeting_disclosure | 29174 | +0.11% (t 4.0) | -0.01% (t -0.5) | -0.01% (t -0.5) | -0.08% (t -2.5) | -0.02% (t -0.4) |
| regulatory | 3036 | -0.04% (t -0.5) | -0.04% (t -1.0) | -0.07% (t -1.4) | -0.30% (t -3.4) | -0.53% (t -3.0) |
| m_and_a | 2464 | -0.02% (t -0.2) | -0.01% (t -0.2) | +0.03% (t 0.4) | +0.21% (t 2.2) | +0.42% (t 2.3) |
| corporate_action | 1998 | +0.61% (t 6.5) | +0.09% (t 1.2) | +0.10% (t 1.0) | +0.09% (t 0.6) | -0.22% (t -1.0) |
| rating_change | 1505 | +0.06% (t 0.5) | +0.01% (t 0.2) | +0.09% (t 1.2) | +0.22% (t 1.7) | +0.36% (t 1.5) |
| management | 1340 | +0.24% (t 2.1) | +0.03% (t 0.4) | +0.01% (t 0.1) | -0.08% (t -0.5) | +0.23% (t 0.9) |
| earnings | 1096 | -0.34% (t -2.2) | -0.09% (t -0.7) | -0.20% (t -1.2) | -0.73% (t -3.2) | -0.83% (t -2.5) |
| capital_raise | 831 | +0.51% (t 3.7) | -0.03% (t -0.3) | -0.10% (t -0.9) | +0.00% (t 0.0) | +0.07% (t 0.2) |
| operations | 398 | +0.63% (t 2.7) | +0.38% (t 2.7) | +0.28% (t 1.4) | +0.20% (t 0.7) | +0.36% (t 0.7) |
| credit_rating | 98 | -0.27% (t -0.6) | +0.36% (t 1.8) | +0.34% (t 1.2) | +0.04% (t 0.1) | +0.20% (t 0.2) |
| governance | 72 | +0.53% (t 1.0) | +0.22% (t 0.4) | +0.39% (t 0.6) | +0.58% (t 0.6) | -0.70% (t -0.6) |
| order_win | 55 | +0.28% (t 0.6) | +0.15% (t 0.5) | +0.21% (t 0.6) | -0.49% (t -0.7) | +0.09% (t 0.1) |

## By lexicon sentiment

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| neutral | 60432 | +0.09% (t 4.8) | +0.00% (t 0.2) | +0.01% (t 0.4) | -0.04% (t -1.8) | -0.00% (t -0.1) |
| positive | 3674 | +0.39% (t 5.5) | +0.13% (t 2.6) | +0.10% (t 1.5) | +0.03% (t 0.3) | +0.03% (t 0.2) |
| negative | 1675 | -0.21% (t -1.9) | -0.21% (t -2.9) | -0.27% (t -2.9) | -0.17% (t -1.3) | -0.61% (t -2.5) |

## By source

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| nse_announcement | 62411 | +0.09% (t 4.7) | +0.00% (t 0.4) | +0.00% (t 0.3) | -0.03% (t -1.7) | -0.01% (t -0.3) |
| moneycontrol | 18 | +0.07% (t 0.1) | +0.95% (t 0.8) | +0.61% (t 0.6) | -1.94% (t -1.2) | -3.77% (t -1.6) |

## Does headline sentiment predict the reaction?

n = 5204, direction agreement 0.505, Spearman 0.018: Sentiment does not reliably predict the price reaction.

