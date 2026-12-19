# Acceptance review

**Synthetic checks passed. MT5 and broker acceptance remain pending.** No real or demo orders were sent. The checkout contained no MetaEditor, MT5 terminal or target broker tick feed. See [data blockers](data_blockers.md).

## Reproduce from the repository root

Use the project Python environment, Python 3.12 and Linux g++ with C++17.

|Command|Observed result|
|---|---|
|`python -m unittest discover -v`|28 tests passed, no failures or skips at review. Includes ingestion, history, filters, order timing, trailing, aborted placement, rejected modification, fill during cancellation, deferred replacement and costs.|
|`python -m validation.parity`|80,000 ordered synthetic ticks produced 1,042 bars in Python and in C++ execution of the actual Tib.mqh header. All 12 fields matched to absolute tolerance 1e−8, using zero for unseeded native ATR.|
|`python -m validation.mock`|Selected EA functions passed under C++ terminal stubs. The Python grid matched the same 17-leg fixture and its separate event clock passed.|

The parity tape has three quotes per millisecond, unchanged prices, reversals and a long alternating run. Bar 1 reaches +50 on tick 625, so strict flow is false. Bar 2 takes 20,050 ticks. Bar 21 hits the upper threshold of 500. Both ATRs are available on bar 100. The checker compares closing time and ordinal, OHLC, count, imbalance, threshold, short and long ATR and flow for every completed bar. The fixture export also round-tripped through DuckDB with all 80,000 source keys and quotes preserved.

## Integrated replay

Regenerated [synthetic.json](synthetic.json) with `python experiment.py` and compared all parsed fields. The earlier 0.25 and 0.30 spacing runs both had zero profit factor, so the lower drawdown selected 0.25. The later synthetic path lost $13.10 with 9 closed legs, profit factor 0.270, $13.97 maximum equity drawdown, 0.09 peak open lots and $17.94 grid-break losses. The assumed commission and swaps were zero. The README synthetic CSV and CLI example reproduced the entire earlier reference result, with 4 completed live bars and 72 events within the requested interval.

## Independent rule checks

- **Input Guide pp. 2–4, 19.** Inspected the reference preset against source defaults, including the requested TIB and Block New Grids overrides. The mocked EA rejects the wrong base currency, unrelated symbols, netting, submission outside demo/tester and an incompatible lot step. It accepts an explicitly configured XAUUSD.c with XAU/USD metadata. Startup excludes an observation 72 hours plus 1 ms old, includes both window endpoints through startup minus 1 ms and keeps an incomplete bar. Re-reading the same cursor changes nothing. A newly appended identical quote at that millisecond counts once.
- **Input Guide pp. 2–3 and Performance Review p. 3.** For a 2300.00/2300.10 quote and ATR 4, both checks require one sell at 2300, eight sell limits from 2301 to 2308, eight buy limits from 2299 to 2292 and boundaries 2291 and 2309. At 0.01 lots each the commitment is 0.17 lots. On the Python tape with one quote each millisecond the center fills at 218 ms, the first pending order arrives at 436 ms and the last at 3706 ms. Native mocked calls are synchronous with no clock. The sell stop moves to 2299 at ask 2298 despite a later ATR change and stays there on a pullback. Initial fill slippage cannot justify relaxing a provisional stop.
- **Restart and error handling.** Mock assertions cover a second owner being rejected, active ID, edges and equity peak recovery, a missed intermediate edge touch, restart from Placing into Aborting, pending acceptance, partial response rejection, timeout locking across restart and blocking new placements on a missing center ticket after acknowledgement. Phase and boundary diagnostics were reviewed in source only. Python exercises the retained winner through a blocked replacement. A partial setup unwinds differently from a completed grid break.
- **Backtest Guide pp. 1, 6, 9, 12 and Performance Review pp. 3, 10.** Published results used same-period calibration. Synthetic results establish no tradable edge. Accept only the target feed with real ticks, fixed 218 ms in Strategy Tester alone, profit in pips off and at least 99% History Quality. Require an earlier calibration period and separate untouched evaluation, including actual commissions, swap and spread.

## Limits and remaining checks

`validation/parity.cpp` includes the original header with math shims. `validation/mock.py` extracts named functions from the EA and substitutes a vector for its dynamic tick array. `mock.cpp` stubs terminal calls, session availability, ownership, distances, quotes and broker responses. It does not compile the full EA, exercise the actual trade library or reproduce terminal event scheduling. Live margin, session boundaries, freeze levels, broker comment preservation, cancellation races, delayed confirmations and restart reconciliation with real inventory still need terminal verification.

For a genuine MT5 indicator comparison, run `python -m validation.parity --export "PATH_TO_MQL5/Files"`. This writes dgt-ticks.csv. Install the EA folder as in the README, copy validation/DGTParity.mq5 to MQL5/Scripts, compile it with F7 and run the script once on a chart. Confirm 80,000 ticks and a newly written dgt-bars.csv in MQL5/Files. Run `python -m validation.parity --compare "PATH_TO_MQL5/Files/dgt-bars.csv"`. Expect 1,042 matched bars. The script issues no trades.

In a separate tester or demo session, record tickets, stops, grid IDs and inventory before restarting with unchanged symbol and magic. Verify no second center or duplicated orders. Interrupt placement and verify cleanup before a replacement. Exercise a rejected stop update and a pending fill during cancellation, confirm broker inventory after the next ticks and verify protection continues during an entry block. Check an ambiguous result prevents new grids until the inventory has been audited. Use the README protocol to capture broker settings and results.
