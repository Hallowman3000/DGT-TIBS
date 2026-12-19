# XAUUSD dynamic grid with tick imbalance bars

Research EA for MT5 hedging accounts and a deterministic Python simulator. Single-center v8.2 style, TIB ATR only. Start with [the rule map](reports/strategy_spec.md), [synthetic results](reports/fixture_results.md), [acceptance checks](reports/acceptance.md) and [missing data](reports/data_blockers.md). All bundled price paths are synthetic.

**The preset is signal-only.** It logs eligibility and sends no orders, including modifications and cancellations. Never switch an occupied demo instance to signal-only expecting it to keep managing trades. Real-account submission is rejected. Stops can slip or gap, and grids accumulate correlated risk.

## Local replay

Use Python 3.12 from the repository root. On Windows use `.venv\Scripts\python.exe` in place of `.venv/bin/python`. The optional C++ checks need g++ with C++17.

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python -m validation.parity
.venv/bin/python -m validation.mock
.venv/bin/python experiment.py
mkdir local
.venv/bin/python synthetic.py local/demo.csv
.venv/bin/python replay.py local/demo.csv --start 1736164800000 --end 1736164860000 --output local/run1
```

Use fresh filenames and output directories. Summary includes startup coverage and realized results. Live bars and order events go to JSON Lines. For a broker export, replace the input with a CSV or Parquet file using [this schema](reports/data_blockers.md). Pass inclusive start and exclusive end as UTC epoch milliseconds. Specify the verified export symbol using `--symbol` and provide `--sessions local/hours.csv` with sorted, disjoint UTC `open_msc,close_msc` pairs (exclusive close). Otherwise every quote is eligible. Broker calendars, holiday closures and DST must be reflected in that file.

Use `--config local/account.json` for overrides of strategy.Config, for example `{"contract":100,"leverage":400,"commission":3.50}` for illustrative USD terms. Match contract units per lot, tick size, volume limits, session hours, stop/freeze distances in price units, commissions per side per lot and signed swaps per lot per UTC day. The simulator assumes full executable-side fills, simple gross notional margin, no currency conversion and no special rollover rules. It cannot certify broker execution. Open inventory is marked to market at the last quote without forced liquidation. Net profit and profit factor use closed legs after costs. A null factor means no gross losses. Grid-break losses aggregate negative net exits attributed to the retiring grid, including protective stops at the break. Data files, databases and generated platform binaries stay out of Git.

## Windows installation and parity

1. In MT5 select **File → Open Data Folder**. Copy the entire `MQL5/Experts/DGT` directory into the terminal's `MQL5\Experts`. Keep Tib.mqh beside DGT.mq5. Open DGT.mq5 in MetaEditor (F4), compile (F7), require zero errors, review warnings and refresh Navigator. Record terminal/compiler builds. See Backtest Guide pp.1–5.
2. For indicator parity copy `validation/DGTParity.mq5` into `MQL5\Scripts` and compile it. From the repository root in PowerShell set `$files` to the full terminal data path ending in `\MQL5\Files`. Use an empty fixture destination or back up existing dgt-ticks.csv and dgt-bars.csv.
3. Run `.venv\Scripts\python.exe -m validation.parity --export "$files"`. Run DGTParity once on a chart, confirm 80,000 input ticks and a fresh dgt-bars.csv, then run `.venv\Scripts\python.exe -m validation.parity --compare "$files\dgt-bars.csv"`. Expect 1,042 matched bars, 12 fields each. This checks TIBs only.

## Reference Strategy Tester protocol

- Use a target broker hedging account with real tick history extending three days before the chosen start. In **View → Strategy Tester** (Ctrl+R), select DGT, the exact XAUUSD chart symbol and custom dates. M5 is a display choice. Set **Every tick based on real ticks**, **Fixed delay 218 ms** and clear **Profit in pips for faster calculations**. Apply delay only here. Reject other delay settings or History Quality below 99%. Save the settings screenshot with each report. The EA cannot enforce the tester dialog.
- Load [XAUUSD.set](MQL5/XAUUSD.set) on Inputs. Match GoldSymbol exactly if using a verified variant. Set SubmitDemo=true **inside the tester** to simulate transactions. Check Journal for coverage, readiness, fill and rejection codes. Confirm actual trades occurred. Use the intended deposit, currency, leverage and broker commissions/swaps. Record these even when zero. Inspect the symbol specification and compare actual contract size, tick increment and stop levels to logs.
- Keep the 50–500 range and three days fixed for the reference. Vary one input at a time on earlier dates. Compare profit factor, drawdown and adjacent settings, lock the selection before opening a later nonoverlapping period, and use no holdout feedback. Keep 218 ms on both. The optional [Pepperstone bounds preset](MQL5/XAUUSD-PepperstoneBounds.set) (offline `--minimum 150 --maximum 300`) reflects only Pepperstone **v8** bounds (Input Guide pp.8–10). That published test also changed ATR and volatility filters. Other examples are Deriv 150–500, HFM 300–500, Just Markets 300–350 and Exness 400–500 (I pp.7, 12, 15, 18). None is a default for this EA.
- Save separate HTML reports, deal and order history, journal and exact .set per run. Record broker/server, symbol, dates and time zone, model, quality, delay, account currency, deposit, leverage, spread distribution, commissions and swaps. Report profit factor, net after costs, closed trades, maximum equity drawdown in currency and percent. Reconstruct gross open lots from timestamp-ordered deals and peak reserved lots including pending orders. Match losing exits to the grid ID and boundary event, adding commission, fees and swaps, to report break losses separately. Flag unmatched records. Performance Review pp.2–3, 9–11 describes same-period calibrated results with cost and trend risk. They supply no independent validation target.

## Demo operations

Use only a dedicated hedging demo after native testing. Assign an unused magic per account and chart across all terminals. Keep symbol, magic and account unchanged through restarts. Enable SubmitDemo and Algo Trading deliberately. Native logs show local synchronous call duration in microseconds, including terminal overhead. No synthetic sleep is added. Recheck active orders, tickets, protective stops and retained winners after every restart. A removed EA makes a best-effort cleanup while submission is enabled. Verify inventory directly, especially during session closure. Parameter edits and restart preserve broker inventory. Never clear a persistent lock without reconciling open orders, positions and deal history. For ambiguous outcomes, halt further entries, flatten the affected demo inventory manually if necessary and use a new unique magic only after reconciliation.
