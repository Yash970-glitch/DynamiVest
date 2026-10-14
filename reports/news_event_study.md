# News event study

Generated 2026-10-14. 78488 story-company events; 74941 newly computed.
Method: Market model on [-260,-21] sessions; CAR windows car_pre_5=(-5, -1), car_0=(0, 0), car_0_1=(0, 1), car_0_5=(0, 5), car_0_20=(0, 20). Benchmark NIF500.
Observations are one per company, session and group (same-day filings share one reaction).

Columns are mean cumulative abnormal return with t-statistic; |t| below 2 is not distinguishable from noise.

## By event type

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| general | 27223 | +0.12% (t 4.3) | +0.01% (t 0.3) | +0.01% (t 0.3) | -0.03% (t -1.1) | -0.03% (t -0.5) |
| meeting_disclosure | 22179 | +0.08% (t 2.6) | -0.00% (t -0.1) | -0.01% (t -0.3) | -0.09% (t -2.5) | -0.04% (t -0.6) |
| regulatory | 2280 | +0.06% (t 0.7) | -0.04% (t -1.1) | -0.11% (t -1.9) | -0.33% (t -3.3) | -0.65% (t -3.2) |
| m_and_a | 1902 | -0.06% (t -0.6) | -0.04% (t -0.7) | +0.02% (t 0.3) | +0.18% (t 1.7) | +0.37% (t 1.8) |
| corporate_action | 1535 | +0.48% (t 4.5) | +0.11% (t 1.3) | +0.16% (t 1.4) | +0.08% (t 0.5) | -0.33% (t -1.3) |
| rating_change | 1156 | -0.04% (t -0.3) | +0.02% (t 0.4) | +0.10% (t 1.2) | +0.22% (t 1.5) | +0.58% (t 2.1) |
| management | 1020 | +0.25% (t 1.9) | +0.12% (t 1.3) | +0.13% (t 1.1) | +0.14% (t 0.8) | +0.29% (t 1.0) |
| earnings | 843 | -0.35% (t -2.0) | -0.12% (t -0.8) | -0.15% (t -0.8) | -0.72% (t -2.8) | -0.92% (t -2.5) |
| capital_raise | 656 | +0.41% (t 2.7) | -0.05% (t -0.6) | -0.13% (t -1.1) | -0.07% (t -0.3) | -0.13% (t -0.3) |
| operations | 290 | +0.74% (t 2.7) | +0.41% (t 2.5) | +0.36% (t 1.6) | +0.29% (t 0.8) | +1.16% (t 1.8) |
| credit_rating | 98 | -0.27% (t -0.6) | +0.36% (t 1.8) | +0.34% (t 1.2) | +0.04% (t 0.1) | +0.20% (t 0.2) |
| governance | 62 | +0.92% (t 1.8) | +0.18% (t 0.3) | +0.39% (t 0.5) | +0.66% (t 0.7) | -0.46% (t -0.4) |
| order_win | 44 | +0.10% (t 0.2) | +0.03% (t 0.1) | -0.10% (t -0.3) | -0.93% (t -1.1) | +0.24% (t 0.1) |

## By lexicon sentiment

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| neutral | 46038 | +0.08% (t 3.9) | -0.00% (t -0.1) | -0.00% (t -0.1) | -0.05% (t -2.1) | -0.01% (t -0.3) |
| positive | 2828 | +0.34% (t 4.2) | +0.17% (t 2.9) | +0.16% (t 2.1) | +0.05% (t 0.5) | +0.02% (t 0.1) |
| negative | 1258 | -0.23% (t -1.7) | -0.18% (t -2.1) | -0.22% (t -2.0) | -0.09% (t -0.5) | -0.64% (t -2.3) |

## By source

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| nse_announcement | 47548 | +0.08% (t 3.8) | +0.00% (t 0.0) | -0.00% (t -0.1) | -0.05% (t -2.0) | -0.02% (t -0.6) |
| moneycontrol | 18 | +0.07% (t 0.1) | +0.95% (t 0.8) | +0.61% (t 0.6) | -1.94% (t -1.2) | -3.77% (t -1.6) |

## Does headline sentiment predict the reaction?

n = 3980, direction agreement 0.509, Spearman 0.017: Sentiment does not reliably predict the price reaction.

