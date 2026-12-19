"""Synthetic checks. Run python -m validation.parity from the checkout."""
import argparse
import csv
from io import StringIO
from math import isclose
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from tib import Builder, Tick

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("time_msc", "seq", "open", "high", "low", "close",
          "count", "imbalance", "threshold", "atr_short", "atr_long", "flow")


def sample():
    # First bar exactly 625 ticks: initial neutral, 287 pairs, 50 buys.
    # One very long but balanced stretch forces the next estimate to cap.
    price = 220000
    for i in range(80000):
        if 1 <= i <= 574 or 626 <= i < 20626:
            price += 1 if i % 2 else -1
        elif 575 <= i <= 625 or 20626 <= i < 24000:
            price += 1
        elif i >= 24000 and i % 9 != 0:
            # Repeats exercise the unchanged tick rule.
            price += (1 + i % 4) * (1 if (i // 991) % 2 else -1)
        yield Tick(1700000000000 + i // 3, i % 3, price / 100, (price + 11) / 100)


def expected():
    b = Builder()
    bars = [bar for t in sample() if (bar := b.push(t)) is not None]
    if (len(bars) < 101 or bars[0].count != 625 or bars[0].flow
            or max(bar.threshold for bar in bars) != 500
            or bars[12].atr_short is not None or bars[13].atr_short is None
            or bars[98].atr_long is not None or bars[99].atr_long is None):
        raise AssertionError("Missing equality, adaptive cap or ATR seed coverage")
    return bars


def compare(stream):
    bars = expected()
    rows = list(csv.reader(stream))
    if len(rows) != len(bars):
        raise AssertionError(f"{len(rows)} native bars vs {len(bars)} Python")
    for i, (row, bar) in enumerate(zip(rows, bars), 1):
        for field, value in zip(FIELDS, row, strict=True):
            want = getattr(bar, field)
            if want is None:
                want = 0  # Native ATR warmup sentinel.
            if not isclose(float(value), want, rel_tol=0, abs_tol=1e-8):
                raise AssertionError(f"bar {i} {field}: native {value}, Python {want}")
    print(f"Matched all {len(bars)} bars × {len(FIELDS)} fields on 80000 synthetic ticks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", type=Path, help="MT5 MQL5/Files directory")
    mode.add_argument("--compare", type=Path, help="MT5 dgt-bars.csv")
    args = parser.parse_args()
    if args.export:
        with (args.export / "dgt-ticks.csv").open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(FIELDS[:2] + ("bid", "ask"))
            writer.writerows((t.time_msc, t.seq, t.bid, t.ask) for t in sample())
    elif args.compare:
        with args.compare.open(newline="") as stream:
            compare(stream)
    else:
        with TemporaryDirectory() as d:
            exe = Path(d) / "parity"
            subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-o", exe,
                            ROOT / "validation/parity.cpp"], check=True)
            ticks = "".join(f"{t.time_msc} {t.seq} {t.bid} {t.ask}\n" for t in sample())
            run = subprocess.run([exe], input=ticks, text=True, capture_output=True, check=True)
            print("C++ execution of Tib.mqh (MT5 runtime untested)")
            compare(StringIO(run.stdout))


if __name__ == "__main__":
    main()
