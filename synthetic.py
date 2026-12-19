"""Generate deterministic XAUUSD-like plumbing tests. No broker observations."""
import csv
import sys

START = 1736164800000


def window(start, legs):
    cents = 260000
    ms = start - 65001 * 1000
    yield ms, 0, 2599.95, 2600.05
    # Exactly 100 balanced-duration bars. 600 alternating then 50 directional.
    for i in range(100):
        for j in range(650):
            cents += (4 if i % 2 == 0 else -4) * (1 if j >= 600 or j % 2 == 0 else -1)
            ms += 1000
            yield ms, 0, (cents-5)/100, (cents+5)/100
    ms = start
    # Neutral pairs keep the initial center stable through sequential placement.
    for j in range(40):
        offset = j % 2
        yield ms, 0, (cents-5+offset)/100, (cents+5+offset)/100
        ms += 109
    for leg in legs:
        for i in range(100):
            if i >= 10:
                cents += round(leg*(i-9)/90) - round(leg*(i-10)/90)
            yield ms, 0, (cents-5)/100, (cents+5)/100
            ms += 109


def rows():
    yield from window(START, (600, -1100, 800, -350))
    yield from window(START + 7 * 86_400_000, (-550, 1000, -700, 290))


if __name__ == "__main__":
    with open(sys.argv[1], "x", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(("time_msc", "seq", "bid", "ask"))
        writer.writerows(rows())
