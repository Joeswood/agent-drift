import importlib
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import print_table

MODULES = [
    ("fig1_chains", "Figure 1: where does the agent drift (22-step chains, no checker)"),
    ("fig2_2x2", "Figure 2: rules file x existing code (single-step 2x2, four projects)"),
    ("fig3_anchors", "Figure 3: three examples kept vs none"),
    ("fig4_gate_notice", "Figure 4: gate experiment, notice experiment, gate cost"),
]


def main():
    start = time.time()
    total = failed = 0
    for name, title in MODULES:
        print(f"== {title}")
        try:
            rows = importlib.import_module(name).checks()
        except SystemExit as e:
            print(e)
            rows = [(name, "module could run", "yes", "no")]
        except Exception:
            traceback.print_exc()
            rows = [(name, "module ran without error", "yes", "no")]
        failed += print_table(rows)
        total += len(rows)
        print()
    print(f"ALL FIGURES: {total - failed} PASS, {failed} FAIL, {total} checks")
    print(f"total time: {time.time() - start:.1f} s", file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
