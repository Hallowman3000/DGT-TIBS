"""Offline single-feed replay. All window boundaries are epoch milliseconds."""
import argparse
import csv
import json
from bisect import bisect_right
from dataclasses import asdict
from itertools import takewhile
from pathlib import Path

from strategy import Config, Engine
from tib import Builder, ticks, warmup


def sessions(path):
    """Read nonoverlapping [open_msc,close_msc) intervals from the broker."""
    with open(path, newline="", encoding="utf-8-sig") as src:
        bounds = [int(row[k]) for row in csv.DictReader(src)
                  for k in ("open_msc", "close_msc")]
    if not bounds or bounds != sorted(set(bounds)) or bounds[0] < 0:
        raise ValueError("Supply ordered disjoint sessions, merging adjacent ones")
    return lambda ms: bisect_right(bounds, ms) % 2 == 1


def run(source, start, end, config, minimum=50, maximum=500, short=14,
        session=None, bars=None):
    if not 0 <= start < end:
        raise ValueError("Expected 0 <= start < end")
    builder = Builder(minimum, maximum, short, 100)
    coverage, live = warmup(builder, takewhile(lambda t: t.time_msc < end, source), start)
    engine = Engine(config) if session is None else Engine(config, session=session)
    n = 0
    first = last = None
    for tick in live:
        closed = builder.push(tick)
        if closed and bars is not None:
            bars.write(json.dumps(closed._asdict(), allow_nan=False) + "\n")
        bar = builder.last
        engine.on_tick(tick, bar.atr_short if bar else None,
                       bar.atr_long if bar else None, bool(bar and bar.flow))
        if not n:
            first = tick.time_msc
        last = tick.time_msc
        n += 1
    if not n:
        raise ValueError("No quotes in evaluation interval")
    return dict(window=[start, end], warmup=coverage, live_ticks=n, first=first,
                last=last, completed_total=builder.bars, ready=builder.ready,
                bounds=[minimum, maximum], short=short, long=100,
                delay_ms=218, settings=asdict(config), results=engine.metrics()), engine.events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feed", type=Path)
    parser.add_argument("--start", required=True, type=int)
    parser.add_argument("--end", required=True, type=int, help="exclusive")
    parser.add_argument("--symbol", default="XAUUSD", choices=["XAUUSD","XAUUSD.c","XAUUSDc"])
    parser.add_argument("--sessions", type=Path)
    parser.add_argument("--config", type=Path, help="JSON object with strategy.Config overrides")
    parser.add_argument("--minimum", default=50, type=int)
    parser.add_argument("--maximum", default=500, type=int)
    parser.add_argument("--short", default=14, type=int)
    parser.add_argument("--output", type=Path, help="new directory for live bars/events and summary")
    args = parser.parse_args()
    config = Config(**json.loads(args.config.read_text())) if args.config else Config()
    session = sessions(args.sessions) if args.sessions else None
    if args.output:
        args.output.mkdir(parents=True)
    from contextlib import nullcontext
    with ((args.output / "bars.jsonl").open("x") if args.output else nullcontext()) as bars:
        summary, events = run(ticks(args.feed), args.start, args.end, config,
                              args.minimum, args.maximum, args.short, session, bars)
    summary.update(symbol=args.symbol, feed=str(args.feed),
                   sessions=str(args.sessions or "all quotes assumed tradable"))
    payload = json.dumps(summary, indent=2, allow_nan=False)
    if args.output:
        (args.output / "summary.json").write_text(payload + "\n")
        with (args.output / "events.jsonl").open("x") as out:
            for event in events:
                out.write(json.dumps(event, allow_nan=False) + "\n")
    print(payload)


if __name__ == "__main__":
    main()
