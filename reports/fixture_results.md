# Synthetic replay results

Run `python experiment.py` from the repository root. [Machine-readable summaries](synthetic.json) include every Config value and exact millisecond boundaries. This deterministic exercise tests accounting and selection logic on invented prices. It does not estimate expected returns or satisfy broker acceptance.

Each XAUUSD-like window starts flat at 12:00 UTC on the stated artificial date and lasts one minute, with 440 quotes at 109 ms intervals. The preceding three-day search finds 65,001 quotes and seeds 100 TIBs. No warmup orders are sent. Both samples use USD 10,000, 1:400 leverage, 100 units per lot, 0.01 lots per leg, 0.01 price tick, fixed 0.10 spread, zero commissions and swaps, continuous session, Block New Grids, 50–500 bounds, 14/100 ATR and fixed 218 ms per request. MT5 History Quality is inapplicable.

|Synthetic window|Spacing × ATR|PF|Net USD|Closed legs|Max equity DD USD (%)|Peak open / committed lots|Breaks|Break losses USD|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Jan 6 2025 reference|0.25|0.000|−22.38|9|22.38 (0.224%)|0.09 / 0.17|1|22.38|
|Jan 6 comparison|0.30|0.000|−27.27|9|27.27 (0.273%)|0.09 / 0.17|1|27.27|
|Jan 13 later path|0.25|0.270|−13.10|9|13.97 (0.140%)|0.09 / 0.17|1|17.94|

Only spacing changed. Earlier profit factors tied, so the smaller drawdown selected 0.25 before scoring the later path. Both earlier candidates and the later evaluation lost money. In the later run the retained sell offset part of the break losses. No positions remained at either window end. The dates identify synthetic test cases and have no connection to the published performance samples.
