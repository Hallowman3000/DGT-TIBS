"""Deterministic event-time XAUUSD replay. No broker connection.

Assumes a USD hedging account, full fills at executable quotes, gross margin
and a fixed signed daily swap per lot. Rates and session must match the feed
for meaningful results. Never advances the clock past the final observation.
"""
from collections import deque
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from math import isclose, isfinite

DELAY_MS = 218
DAY_MS = 86_400_000
EPS = 1e-9


@dataclass(frozen=True)
class Config:
    deposit: float = 10000
    leverage: float = 400
    contract: float = 100
    tick_size: float = .01
    commission: float = 0  # per lot per side
    swap_long: float = 0
    swap_short: float = 0
    levels: int = 8
    block_flow: bool = True
    lots: float = .01
    min_lots: float = .01
    lot_step: float = .01
    max_lots: float = 100
    max_exposure: float = .34
    max_drawdown: float = .20  # fraction
    max_spread: float = .50
    stop_distance: float = 0  # quoted price units
    freeze_distance: float = 0
    spacing: float = .25
    trail_start: float = .50
    trail_distance: float = .25
    trail_step: float = .05
    volatility_limit: float = 2.
    center_buy: bool = False
    upper_buy_stop: bool = False
    lower_sell_stop: bool = False

    def __post_init__(self):
        if not all(map(isfinite, vars(self).values())):
            raise ValueError("nonfinite configuration")
        if (type(self.levels) is not int or not 1 <= self.levels <= 100 or
                min(self.deposit, self.leverage, self.contract, self.tick_size,
                    self.spacing, self.trail_start, self.trail_distance, self.trail_step,
                    self.min_lots, self.lot_step, self.max_exposure) <= 0 or
                min(self.max_spread, self.commission, self.stop_distance,
                    self.freeze_distance, self.volatility_limit) < 0 or
                not 0 < self.max_drawdown <= 1):
            raise ValueError("invalid strategy or account limits")
        units = self.lots / self.lot_step
        if not self.min_lots <= self.lots <= self.max_lots or not isclose(
                units, round(units), abs_tol=EPS, rel_tol=0):
            raise ValueError("fixed volume outside broker limits or step")


@dataclass(frozen=True)
class Grid:
    id: int
    atr: float
    center: float
    upper: float
    lower: float


@dataclass(frozen=True)
class Order:
    grid: Grid
    level: int  # signed index, zero for center
    side: int   # +1 buy, -1 sell
    price: float

    @property
    def key(self):
        return self.grid.id, self.level


@dataclass
class Position:
    grid: Grid
    side: int
    entry: float
    stop: float
    swap: float = 0


def rounded(price, step):
    unit = Decimal(str(step))
    return float((Decimal(str(price)) / unit).to_integral_value(rounding=ROUND_HALF_UP) * unit)


def layout(config, grid_id, center, atr):
    """Round absolute prices independently, never accumulate rounding error."""
    spacing = Decimal(str(atr)) * Decimal(str(config.spacing))

    def price(i):
        return rounded(Decimal(str(center)) + i * spacing, config.tick_size)

    n = config.levels
    grid = Grid(grid_id, atr, center, price(n+1), price(-n-1))
    orders = []
    for i in range(1, n + 1):
        orders.append(Order(grid, i, 1 if config.upper_buy_stop else -1, price(i)))
        orders.append(Order(grid, -i, -1 if config.lower_sell_stop else 1, price(-i)))
    return grid, orders


class Engine:
    def __init__(self, config=Config(), session=lambda ms: True):
        self.c, self.session = config, session
        self.guard = max(config.stop_distance, config.freeze_distance)
        self.state = "idle"
        self.grid = self.tick = None
        self.grid_id = 0
        self.pending, self.positions = {}, {}
        self.requests = deque()
        self.events = []
        self.peak = self.equity = config.deposit
        self.max_dd = self.max_dd_pct = self.peak_lots = self.peak_committed = 0.
        self.wins = self.losses = self.break_losses = 0.
        self.trades = self.breaks = 0
        self.abort = False
        self.last_flow = None

    def _log(self, event, **fields):
        self.events.append(dict(time_msc=self.tick.time_msc, seq=self.tick.seq,
                                event=event, **fields))

    def _send(self, action, key, payload=None):
        due = self.tick.time_msc + DELAY_MS
        self.requests.append((due, action, key, payload))
        self._log("request", action=action, key=key, due=due)

    def _quote(self, side):
        return self.tick.ask if side > 0 else self.tick.bid

    def _gross(self, p):
        return (self._quote(-p.side) - p.entry) * p.side * self.c.contract * self.c.lots

    def _mark(self):
        c = self.c
        self.equity = c.deposit + self.wins - self.losses + sum(
            self._gross(p) + p.swap - c.commission*c.lots for p in self.positions.values())
        self.peak = max(self.peak, self.equity)
        self.max_dd = max(self.max_dd, self.peak - self.equity)
        self.max_dd_pct = max(self.max_dd_pct, 100*(1-self.equity/self.peak))
        self.peak_lots = max(self.peak_lots, len(self.positions)*c.lots)
        committed = (len(self.positions) + len(self.pending))*c.lots
        self.peak_committed = max(self.peak_committed, committed)

    def metrics(self):
        return dict(profit_factor=self.wins/self.losses if self.losses else None,
                    net_profit=self.wins-self.losses, trade_count=self.trades,
                    max_equity_drawdown=self.max_dd, max_equity_drawdown_pct=self.max_dd_pct,
                    peak_exposure_lots=self.peak_lots, peak_committed_lots=self.peak_committed,
                    grid_breaks=self.breaks, grid_break_losses=self.break_losses,
                    ending_equity=self.equity, open_positions=len(self.positions),
                    pending_orders=len(self.pending), in_flight=len(self.requests))

    def _legal(self, order):
        price = order.price
        sl = order.grid.lower if order.side > 0 else order.grid.upper
        if order.level:
            distance = (price-self._quote(order.side)) * (1 if order.level > 0 else -1)
        else:
            distance = (self._quote(-order.side)-sl)*order.side
        return (min(price, sl) > 0 and distance > self.guard+EPS
                and (price-sl)*order.side > self.guard+EPS)

    def _admissible(self, atr, long_atr, flow):
        c = self.c
        if not all(v is not None and isfinite(v) and v > 0 for v in (atr, long_atr)):
            return False
        if (c.block_flow and flow) or (c.volatility_limit and atr > long_atr*c.volatility_limit):
            return False
        total = (len(self.positions) + len(self.pending) + 1 + 2*c.levels)*c.lots
        return (self.tick.ask-self.tick.bid <= c.max_spread+EPS
                and total <= c.max_exposure+EPS
                and self.equity > self.peak*(1-c.max_drawdown)
                and total*c.contract*self.tick.ask/c.leverage < self.equity
                and atr*c.spacing+EPS >= c.tick_size)

    def _fill(self, order):
        price = self._quote(order.side)
        sl = order.grid.lower if order.side > 0 else order.grid.upper
        self.positions[order.key] = Position(order.grid, order.side, price, sl)
        self._log("fill", key=order.key, side=order.side, price=price, stop=sl)

    def _close(self, key, reason):
        p = self.positions.pop(key)
        net = self._gross(p) + p.swap - 2*self.c.lots*self.c.commission
        self.wins += max(net, 0)
        self.losses += max(-net, 0)
        self.trades += 1
        if reason == "break":
            self.break_losses += max(-net, 0)
        self._log("close", key=key, reason=reason, price=self._quote(-p.side), net=net)

    def _broker(self):
        # A fill can beat an in-flight cancel. Newly filled positions already
        # have their protective stops, including across a gap through the edge.
        for key, order in list(self.pending.items()):
            direction = 1 if order.level > 0 else -1
            if direction*(self._quote(order.side)-order.price) >= -EPS:
                del self.pending[key]
                self._fill(order)
        self._mark()
        g = self.grid
        if g and self.state == "active" and (
                self.tick.ask >= g.upper or self.tick.bid <= g.lower):
            self.breaks += 1
            self.state = "retiring"
            self._log("break", grid=g.id)
        for key, p in list(self.positions.items()):
            if p.side*(self._quote(-p.side)-p.stop) <= EPS:
                broken = self.state == "retiring" and p.grid == g and not self.abort
                self._close(key, "break" if broken else "stop")

    def _valid_stop(self, p, sl):
        d = p.side*(self._quote(-p.side)-sl)
        return (d > self.guard+EPS
                and p.side*(sl-p.stop) > EPS
                and p.side*(sl-p.stop)+EPS >= self.c.trail_step*p.grid.atr)

    def _place_next(self):
        if self.remaining:
            order = self.remaining.popleft()
            self._send("place", order.key, order)
        else:
            self.state = "active"
            self._log("active", grid=self.grid.id)

    def _execute(self, action, key, value):
        if action == "center":
            side = value.side
            g, orders = layout(self.c, key[0], self._quote(side), value.grid.atr)
            if not self._legal(value):
                self.state = "idle"
                self._log("reject", action=action, key=key)
                return
            self.grid = g
            self.remaining = deque(orders)
            self._fill(value)
            # Provisional protective stop uses the signal quote. On slippage
            # the actual fill becomes the center before placing any levels.
            self.positions[key].grid = g
            final = g.lower if side > 0 else g.upper
            if side * (final - self.positions[key].stop) > EPS:
                self._send("rebase", key, final)
            else:
                self._place_next()
        elif action in ("rebase", "place"):
            crossed = self.tick.ask >= self.grid.upper or self.tick.bid <= self.grid.lower
            invalid = crossed or self.tick.ask-self.tick.bid > self.c.max_spread+EPS
            if action == "rebase":
                p = self.positions.get(key)
                invalid |= p is None or p.side*(self._quote(-p.side)-value) <= self.guard+EPS
            else:
                invalid |= not self._legal(value)
            if invalid:
                self._log("reject", action=action, key=key)
                self.state, self.abort = "retiring", True
                self.remaining.clear()
            else:
                if action == "rebase":
                    p.stop = value
                    self._log("rebase", key=key, stop=value)
                else:
                    self.pending[key] = value
                    self._log("placed", key=key, price=value.price)
                self._place_next()
        elif action == "cancel" and key in self.pending:
            order = self.pending[key]
            if abs(order.price-self._quote(order.side)) > self.c.freeze_distance+EPS:
                del self.pending[key]
                self._log("cancel", key=key)
            else:
                self._log("reject", action=action, key=key)
        elif action == "close" and key in self.positions:
            self._close(key, "abort" if self.abort else "break")
        elif action == "modify" and key in self.positions:
            p = self.positions[key]
            if self._valid_stop(p, value):
                p.stop = value
                self._log("trail", key=key, stop=value)
            else:
                self._log("reject", action=action, key=key)

    def _manage(self):
        if self.state == "placing":
            return
        if self.state == "active" and not self.pending and not any(
                p.grid == self.grid for p in self.positions.values()):
            self.state = "retiring"
        busy = {key for _, _, key, _ in self.requests}
        retiring = self.state == "retiring"
        if retiring:
            for key in self.pending:
                if key not in busy:
                    self._send("cancel", key)
        for key, p in self.positions.items():
            if key in busy:
                continue
            if retiring and p.grid == self.grid and (self.abort or self._gross(p)+p.swap < -EPS):
                self._send("close", key)
                continue
            exit_price = self._quote(-p.side)
            if p.side*(exit_price-p.entry)+EPS >= self.c.trail_start*p.grid.atr:
                sl = rounded(exit_price-p.side*self.c.trail_distance*p.grid.atr, self.c.tick_size)
                if self._valid_stop(p, sl):
                    self._send("modify", key, sl)
        if retiring and not self.pending and not any(
                key[0] == self.grid.id for _, _, key, _ in self.requests):
            self._log("retired", grid=self.grid.id)
            self.state, self.grid, self.abort = "idle", None, False

    def on_tick(self, tick, atr_short, atr_long, flow):
        if not (0 < tick.bid <= tick.ask and isfinite(tick.ask)):
            raise ValueError("invalid quote")
        if self.tick is not None:
            if (tick.time_msc, tick.seq) <= (self.tick.time_msc, self.tick.seq):
                raise ValueError("non-increasing tick key")
            days = tick.time_msc//DAY_MS - self.tick.time_msc//DAY_MS
            if days:
                for p in self.positions.values():
                    rate = self.c.swap_long if p.side > 0 else self.c.swap_short
                    p.swap += days*self.c.lots*rate
        self.tick = tick
        if flow != self.last_flow:
            self._log("flow", one_sided=flow)
            self.last_flow = flow
        if not self.session(tick.time_msc):
            self._mark()
            return
        self._broker()
        self._mark()
        while self.requests and self.requests[0][0] <= tick.time_msc:
            _, action, key, value = self.requests.popleft()
            self._execute(action, key, value)
        self._mark()
        self._manage()
        if self.state == "idle" and self._admissible(atr_short, atr_long, flow):
            side = 1 if self.c.center_buy else -1
            g, orders = layout(self.c, self.grid_id + 1, self._quote(side), atr_short)
            center = Order(g, 0, side, g.center)
            if self._legal(center) and all(map(self._legal, orders)):
                self.state = "placing"
                self.grid_id = g.id
                self._send("center", center.key, center)
