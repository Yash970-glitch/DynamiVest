# News event study

Generated 2026-10-14. 3547 story-company events; 1342 newly computed.
Method: Market model on [-260,-21] sessions; CAR windows car_pre_5=(-5, -1), car_0=(0, 0), car_0_1=(0, 1), car_0_5=(0, 5), car_0_20=(0, 20). Benchmark NIF500.
Observations are one per company, session and group (same-day filings share one reaction).

Columns are mean cumulative abnormal return with t-statistic; |t| below 2 is not distinguishable from noise.

## By event type

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| general | 1271 | +0.06% (t 0.6) | -0.01% (t -0.2) | -0.10% (t -1.2) | -0.19% (t -1.4) | -0.32% (t -1.3) |
| meeting_disclosure | 977 | -0.14% (t -1.0) | -0.03% (t -0.5) | +0.01% (t 0.1) | +0.01% (t 0.0) | +0.03% (t 0.1) |
| m_and_a | 97 | +0.54% (t 1.3) | -0.07% (t -0.3) | +0.30% (t 1.0) | +0.88% (t 1.9) | -0.30% (t -0.3) |
| regulatory | 87 | +0.65% (t 1.4) | -0.29% (t -1.4) | -0.28% (t -0.9) | -0.27% (t -0.5) | -1.20% (t -1.2) |
| capital_raise | 66 | +0.09% (t 0.2) | -0.19% (t -0.8) | -0.41% (t -1.1) | -0.10% (t -0.2) | -0.66% (t -0.7) |
| corporate_action | 51 | +0.51% (t 0.9) | -0.22% (t -0.6) | -0.56% (t -1.1) | -1.22% (t -2.0) | -0.14% (t -0.1) |
| rating_change | 39 | +0.45% (t 0.9) | +0.06% (t 0.3) | +0.24% (t 0.7) | +0.50% (t 0.9) | +3.07% (t 2.5) |
| earnings | 33 | +0.31% (t 0.3) | -0.18% (t -0.2) | -0.72% (t -0.9) | -0.71% (t -0.7) | +0.29% (t 0.2) |
| management | 31 | +0.22% (t 0.3) | +0.77% (t 1.3) | +0.37% (t 0.6) | +1.09% (t 1.1) | -0.41% (t -0.2) |
| operations | 10 | -0.25% (t -0.2) | +0.42% (t 0.8) | +0.87% (t 1.2) | +2.69% (t 1.5) | +5.03% (t 1.5) |

## By lexicon sentiment

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| neutral | 2064 | -0.04% (t -0.4) | -0.03% (t -0.6) | -0.03% (t -0.4) | -0.04% (t -0.3) | -0.06% (t -0.3) |
| positive | 152 | +0.35% (t 1.0) | -0.19% (t -0.8) | -0.22% (t -0.7) | -1.02% (t -2.4) | -0.97% (t -1.3) |
| negative | 46 | +1.36% (t 1.9) | +0.45% (t 1.1) | +0.20% (t 0.4) | +0.69% (t 1.2) | -2.11% (t -1.8) |

## By source

| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |
|---|---|---|---|---|---|---|
| nse_announcement | 2123 | -0.01% (t -0.1) | -0.04% (t -0.9) | -0.04% (t -0.6) | -0.06% (t -0.6) | -0.13% (t -0.7) |
| moneycontrol | 18 | +0.07% (t 0.1) | +0.95% (t 0.8) | +0.61% (t 0.6) | -1.94% (t -1.2) | -3.77% (t -1.6) |

## Does headline sentiment predict the reaction?

n = 193, direction agreement 0.43, Spearman -0.002: Sentiment does not reliably predict the price reaction.

