"""Run a predeclared spacing comparison on synthetic data, then lock one choice."""
from dataclasses import replace
import json
from replay import run
from strategy import Config
from synthetic import START, rows
from tib import Tick


def evaluate(start, config):
    quotes = (Tick(*r) for r in rows())
    summary, events = run(quotes, start, start + 60000, config)
    assert summary["warmup"]["ready"]
    assert events and min(e["time_msc"] for e in events) >= start
    assert summary["results"]["trade_count"] > 0
    return summary


def experiment():
    reference = Config()
    candidates = [reference, replace(reference, spacing=.30)]
    train = [evaluate(START, c) for c in candidates]

    def rank(i):
        result = train[i]["results"]
        pf = result["profit_factor"]
        return (pf if pf is not None else -1, -result["max_equity_drawdown"])

    chosen = candidates[max(range(len(train)), key=rank)]
    return dict(source="synthetic.py only, XAUUSD-like USD, 0.10 spread, all quotes tradable",
                rule="Highest defined PF, then lowest absolute DD, then reference",
                earlier=train, later=evaluate(START + 7 * 86400000, chosen))


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2, allow_nan=False))
