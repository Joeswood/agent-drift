import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def print_table(rows):
    head = ("figure", "quantity", "expected", "recomputed", "result")
    body = [(f, q, e, r, "PASS" if e == r else "FAIL") for f, q, e, r in rows]
    widths = [max(len(str(x[i])) for x in [head] + body) for i in range(5)]
    line = "  ".join("{:<%d}" % w for w in widths[:4]) + "  {}"
    print(line.format(*head))
    print(line.format(*["-" * w for w in widths]))
    for b in body:
        print(line.format(*b))
    failed = sum(1 for b in body if b[4] == "FAIL")
    print()
    print(f"{len(body) - failed} PASS, {failed} FAIL, {len(body)} checks")
    return failed


def main(checks):
    start = time.time()
    failed = print_table(checks())
    print(f"time: {time.time() - start:.1f} s")
    sys.exit(1 if failed else 0)
