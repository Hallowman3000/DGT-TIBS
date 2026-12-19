# XAUUSD single-entry grid specification

Page numbers refer to the printed footer. **I** is *DGT Grid EA v8 & v8.2 Input Guide*, **P** is *DGT Grid EA Performance Review*, **B** is *DGT Grid EA How to Backtest*. The uploaded Input Guide has no “(1)” suffix. The pasted brief takes precedence. No AGENTS.md was present. This is an independent interpretation. I p.1 and P p.1 credit Chen, Chen and Jang and López de Prado’s *Advances in Financial Machine Learning* (2018). The book was unavailable here. Its tick-rule and expected-imbalance concepts motivate the implementation, without claiming an exact estimator from the book or the published EA.

## Source map

|Behavior|Source and decision|Implementation and fixtures|
|---|---|---|
|Gold, broker-specific contracts|I pp.5, 13, 16, 19 and P p.3. Exact chart/input agreement, XAUUSD prefix, XAU base and USD profit, hedging only per brief. Variant examples XAUUSD.c and XAUUSDc. Offline exports require operator verification.|DGT.mq5 OnInit, ValidLots, Session and preflight. See acceptance report for broker checks.|
|ATR source|I pp.1, 3–4 and P p.3. Use completed TIBs throughout. The brief overrides the OHLCV and Log Only defaults. Omit optional time-bar control.|tib.py Builder, Tib.mqh Push, tests/test_tib.py and validation/parity.py|
|Startup and ordering|I p.4 gives three days. Brief fixes 72 elapsed hours and prohibits historical trades. Use [boundary − 259200000, boundary) in ms. The native boundary uses the startup timestamp, falling back to the first valid quote. Keep partial bar, prior sign, previous close and estimator. Readiness depends on completed bars even when history is sparse.|warmup, DGT.mq5 Ingest, tests/test_tib.py window and empty cases|
|Adaptive imbalance|I pp.1, 4 specify bounds 50–500, window 20 and flow sensitivity. Formula and initialization below are design choices. Narrow range must stay within global bounds.|Builder._estimate and Tib.Push, adaptive, bounds and strict equality tests|
|Layout|I pp.2–3, 13, 16 and P p.3. v8 uses eight centers, seven orders per side and stops at level eight. Excluded here. v8.2 uses one center, eight orders per side and stops at level nine.|DGT.mq5, strategy.py and tests/test_strategy.py|
|Direction and size|I p.3. Default Sell center, upper Sell Limits, lower Buy Limits. Alternatives Buy center, upper Buy Stops and lower Sell Stops. Each leg 0.01 lots. Reject unsupported volume to preserve fixed risk. Unique magic overrides example 250617.|DGT.mq5 inputs, XAUUSD.set, strategy.Config|
|Trailing and break|I pp.2–3, P pp.3, 10. At 0.50 ATR profit trail by 0.25 ATR, minimum move 0.05 ATR. Close losers on break. See retention policy below.|DGT.mq5 and Engine, strategy tests|
|Entry filters|I pp.4, 19 and P pp.3, 10. Pause above 2× long ATR or on flagged flow in Block mode. Market hours and cost sensitivity matter. Spread, gross volume and equity controls below are design choices.|Engine.on_tick, DGT.mq5, strategy tests|
|Restart|I pp.2, 19. v8.2 keeps trades and stops on restart or parameter edit. Keep magic and symbol stable. Signal-only and demo restrictions take priority over cleanup.|DGT.mq5 persistence and broker reconciliation, acceptance report|
|Test execution|B pp.1, 5–7, 9–12, I pp.5, 8, 13, 16, 19, P pp.3, 10. Real ticks, ≥99% quality, account currency, broker-specific conditions. Fixed 218 ms per brief.|replay.py and Engine, timing tests, README Windows protocol|

## Tick and bar decisions

Process every valid source record. Use a stable (time_msc, seq) key, preserving source ordinal for ties. Identical quotes count independently. Reject duplicate keys offline. Native CopyTicksRange uses an inclusive millisecond cursor plus records already consumed there. This relies on an append-only broker tape with stable ordering. No reconstruction of unreported ticks is possible.

Use the midpoint rounded half up to eight decimal places, including on feeds also reporting last trade. The first quote counts with sign zero. A rise adds one, a fall subtracts one, equality carries the preceding sign even across a bar boundary. Close on the first absolute cumulative sum reaching the frozen target. There is no tick-count timeout. With 20 completed bars of lengths n and signed sums s, the next target is

    clamp(ceil(mean(n) × abs(mean(s/n)) − 1e−9), minimum, maximum)

The small tolerance limits floating-point roundoff at integers. Earlier bars use the minimum. Pooling signs across ticks would cancel mean duration, preventing growth from the minimum. Equal bar weights allow adaptation. Set flow on completion exactly when 4 × count < target². The latest completed flag persists to the next close. Log Only records flags without gating.

OHLC uses all midpoints including first and closing quotes. TR spans the current high, low and previous close, using high minus low alone for bar one. Seed each ATR with its first N true ranges averaged, then update as ((N−1) × previous ATR + TR)/N. Short N=14 and long N=100. Neither a partial bar nor the current quote alone can override the completed estimates. Require positive ATRs before entry.

## Position policy and execution

Freeze the signal's short ATR A. Use executable center fill (sell bid or buy ask) and compute each absolute level independently as center ± k × 0.25A, rounded to nearest broker tick with ties up. Reject invalid or collapsed geometry. Each buy has a lower protective stop and each sell an upper stop. Measure profits and trail on bid for buys and ask for sells. Round candidate stops and never relax an existing stop. Broker minimum distances may prevent updates.

Confirm a break on ask at or above the upper edge or bid at or below the lower edge, including a gap. Retire outstanding orders and losing inventory. Nonlosers, including breakeven, retain protection and can continue trailing under their own grid ATR. They count towards future exposure. Reconcile before replacing. Recheck filters on the new quote. Management continues under entry blocks. Reference caps are 0.50 USD/oz spread, 0.34 gross lots including reserved orders and 20% drawdown from peak equity. These are admission checks, not guaranteed loss limits.

Offline order of events is broker triggers, due client actions, then new decisions using indicators through this quote. A request issued at t is eligible at the first quote with time ≥ t + 218 ms. A later dependent submission has its own delay. Resting fills and server stops have no second wait. MT5 alone applies tester latency. Synchronous native calls can serialize over many quotes, while offline management requests may share a timestamp. Event parity of entire order books is therefore not assumed.

## Native safeguards and known approximations

- OnInit uses the later of server time at second resolution and the latest visible symbol tick, then requests through boundary minus 1 ms. If a pre-start chunk repeatedly fails, the EA logs the gap and skips that chunk after three failures. A live read error stalls new starts while inventory management continues. This assumes broker history is append-only. Archive the coverage log.
- Eligible reserves gross symbol volume, account order slots and summed OrderCalcMargin estimates for all legs. Broker admission is authoritative. Place submits the center with a provisional SL, updates geometry to its fill and tightens that SL only when necessary. It then submits +1, −1, …, +8, −8 sequentially. With continuous quotes and no rebase the last submission completes no earlier than 17 × 218 = 3,706 ms in reference replay.
- Manage reconciles current orders and positions by symbol, magic and grid tag on ticks. A failed setup aborts the partial grid, including winners. A completed break instead classifies by executable floating P/L plus swap before commission. A request already sent can complete after prices reverse. Independent simulated exits and modifications can share a due time. Native requests run synchronously. A rejected change leaves the previous stop in place for reevaluation.
- Persistent terminal variables store phase, ID, boundaries, peak and lock state under account and magic. Grid labels encode the ATR scaled by 10⁸. A terminal-local owner flag guards against simultaneous submission. Broker comment truncation, terminal migration and external changes can defeat reconciliation. Audit inventory after a lock or interruption. Input changes can alter future trailing multipliers, while existing grid ATR and levels remain fixed.
