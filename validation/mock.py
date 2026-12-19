"""Exercise selected DGT.mq5 functions against simulated terminal APIs."""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EA = ROOT / "MQL5/Experts/DGT"
source = (EA / "DGT.mq5").read_text()
declarations = source[source.index("enum FlowPolicy"):source.index("double Info(")]
functions = ["Info", "Current", "Snap", "CanSend", "Store", "Transition", "Lock", "Result",
             "ValidLots", "OnInit", "Breach", "Ready", "Ingest",
             "Guard", "Kind", "IsBuy", "Legal", "Place", "Trail"]


def extract(name):
    # All selected functions have either one line or an unindented closing brace.
    m = re.search(rf"^\w+ {name}\([^)]*\)\s*\{{(?:[^{{}}]*\}}|.*?^\}})", source, re.M | re.S)
    if not m:
        raise ValueError(f"Cannot locate {name} in DGT.mq5")
    return m.group()


def replay_check():
    """Match the mocked 2300 sell grid with offline orders, including timing."""
    from strategy import Engine
    from tib import Tick

    engine = Engine()
    for ms in range(3707):
        engine.on_tick(Tick(ms, 0, 2300., 2300.1), 4., 4., False)
        assert len(engine.positions) == int(ms >= 218)
        assert len(engine.pending) == max(0, ms // 218 - 1)
    p = engine.positions[1, 0]
    assert (p.entry, p.stop, p.side) == (2300, 2309, -1)
    assert (p.grid.lower, p.grid.upper) == (2291, 2309)
    for i in range(1, 9):
        upper, lower = engine.pending[1, i], engine.pending[1, -i]
        assert (upper.side, upper.price) == (-1, 2300+i)
        assert (lower.side, lower.price) == (1, 2300-i)
    assert abs(engine.metrics()["peak_committed_lots"] - .17) < 1e-9
    print("Python grid matched the same 17-leg fixture and 218 ms schedule")


if __name__ == "__main__":
    code = declarations + "\n".join(map(extract, functions))
    code = code.replace("MqlTick buf[];", "std::vector<MqlTick> buf;")
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "selected.hpp").write_text(code)
        exe = Path(d) / "check"
        subprocess.run(["g++", "-std=c++17", "-I", EA, "-I", d,
                        ROOT / "validation/mock.cpp", "-o", exe], check=True)
        subprocess.run([exe], check=True, cwd=d)
    replay_check()
