"""Streaming XAUUSD tick imbalance bars. Times are Unix milliseconds."""

from collections import deque
from itertools import chain
from math import ceil, floor, isfinite
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple

LOOKBACK_MS = 3 * 86_400_000
WINDOW = 20


class Tick(NamedTuple):
    time_msc: int
    seq: int
    bid: float
    ask: float


class Bar(NamedTuple):
    time_msc: int
    seq: int
    open: float
    high: float
    low: float
    close: float
    count: int
    imbalance: int
    threshold: int
    atr_short: float | None
    atr_long: float | None
    flow: bool


def _check(t: Tick, previous: Tick | None) -> None:
    if (type(t.time_msc) is not int or type(t.seq) is not int or
            min(t.time_msc, t.seq) < 0 or
            t.bid is None or t.ask is None or
            not 0 < t.bid <= t.ask or not isfinite(t.ask)):
        raise ValueError(f"Invalid quote: {t}")
    if previous is not None and t[:2] <= previous[:2]:
        raise ValueError(f"Repeated or out-of-order tick key: {t[:2]}")


def ticks(path: str | Path) -> Iterator[Tick]:
    """Sort one local feed by its explicit integer keys. Never infer tie order."""
    import duckdb

    path = Path(path).resolve(strict=True)
    if not path.is_file() or any(c in str(path) for c in '*?['):
        raise ValueError(f"Expected one local feed without glob characters: {path}")
    sources = {
        '.csv': "read_csv(?, header=true, delim=',', all_varchar=true)",
        '.parquet': "read_parquet(?)",
    }
    source = sources.get(path.suffix.lower())
    if not source:
        raise ValueError("Expected .csv or .parquet")
    # Validate integer syntax before casting. DuckDB otherwise rounds fractions.
    query = f"""
        SELECT CASE WHEN regexp_full_match(time_msc::VARCHAR, '[0-9]+')
                    THEN time_msc::BIGINT ELSE error('Invalid time_msc') END AS ms,
               CASE WHEN regexp_full_match(seq::VARCHAR, '[0-9]+')
                    THEN seq::BIGINT ELSE error('Invalid seq') END AS ordinal_id,
               bid::DOUBLE, ask::DOUBLE
          FROM {source}
         ORDER BY ms, ordinal_id
    """
    previous = None
    with duckdb.connect() as db:
        db.execute(query, [str(path)])
        while rows := db.fetchmany(8192):
            for row in rows:
                t = Tick(*row)
                _check(t, previous)
                previous = t
                yield t
    if previous is None:
        raise ValueError(f"No quotes: {path}")


class _Wilder:
    def __init__(self, period: int):
        self.period = period
        self.n = 0
        self.total = 0.0
        self.value = None

    def update(self, tr: float) -> float | None:
        if self.value is None:
            self.n += 1
            self.total += tr
            if self.n == self.period:
                self.value = self.total / self.period
        else:
            self.value = (self.value * (self.period - 1) + tr) / self.period
        return self.value


class Builder:
    """Mutable state for one feed. Only completed bars change ATR and flow."""

    def __init__(self, minimum=50, maximum=500, short=14, long=100):
        if (any(type(v) is not int for v in (minimum, maximum, short, long))
                or not 50 <= minimum < maximum <= 500 or min(short, long) < 1):
            raise ValueError("Require integer 50 <= minimum < maximum <= 500 and positive ATR periods")
        self.minimum = self.threshold = minimum
        self.maximum = maximum
        self._short, self._long = _Wilder(short), _Wilder(long)
        self._window: deque[Bar] = deque(maxlen=WINDOW)
        self._previous: Tick | None = None
        self._price = None
        self._sign = 0
        self.count = self.imbalance = self.bars = 0
        self.last: Bar | None = None

    @property
    def ready(self) -> bool:
        return (self.last is not None and self.last.atr_short is not None
                and self.last.atr_long is not None)

    def _estimate(self) -> int:
        # Equal weight per bar for the signed mean. Pooling all ticks would
        # cancel mean length and lock the threshold at its initial minimum.
        # Keep the order of floating point additions identical to Tib.mqh.
        total = bias = 0.0
        for bar in self._window:
            total += bar.count
            bias += bar.imbalance / bar.count
        raw = ceil(total * abs(bias) / (WINDOW * WINDOW) - 1e-9)
        return max(self.minimum, min(self.maximum, raw))

    def push(self, tick: Tick) -> Bar | None:
        _check(tick, self._previous)
        self._previous = tick
        mid = floor((tick.bid + tick.ask) * 0.5 * 1e8 + 0.5) / 1e8
        if self._price is not None and mid != self._price:
            self._sign = 1 if mid > self._price else -1
        self._price = mid
        if not self.count:
            self._open = self._high = self._low = mid
        self._high = max(self._high, mid)
        self._low = min(self._low, mid)
        self.count += 1
        self.imbalance += self._sign
        if abs(self.imbalance) < self.threshold:
            return None

        previous = self.last.close if self.last else self._open
        tr = max(self._high, previous) - min(self._low, previous)
        self.last = Bar(tick.time_msc, tick.seq, self._open, self._high, self._low,
                        mid, self.count, self.imbalance, self.threshold,
                        self._short.update(tr), self._long.update(tr),
                        4 * self.count < self.threshold ** 2)
        self.bars += 1
        self._window.append(self.last)
        if len(self._window) == WINDOW:
            self.threshold = self._estimate()
        self.count = self.imbalance = 0
        return self.last


def warmup(builder: Builder, source: Iterable[Tick], start: int) -> tuple[dict, Iterator[Tick]]:
    """Consume only the preceding 72 hours into a fresh builder. Return live tail."""
    if builder.bars or builder.count:
        raise ValueError("Warmup needs a fresh builder")
    feed = iter(source)
    first = last = None
    n = 0
    for tick in feed:
        if tick.time_msc >= start:
            feed = chain((tick,), feed)
            break
        if tick.time_msc >= start - LOOKBACK_MS:
            builder.push(tick)
            if not n:
                first = tick.time_msc
            last = tick.time_msc
            n += 1
    return dict(tick_count=n, first_msc=first, last_msc=last, bars=builder.bars,
                partial_count=builder.count, ready=builder.ready), feed
