"""p2phealth command line.

  python -m p2phealth lint models/*.bpmn          # check BPMN diagrams (exit 1 on errors)
  python -m p2phealth replay MODEL "A" "B" "C"    # does one path fit the diagram?
"""
import argparse
import sys

from .bpmn import Replayer, load
from .lint import RULES, check


def main(argv=None):
    ap = argparse.ArgumentParser(prog="p2phealth")
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("lint", help="check BPMN 2.0 files")
    lp.add_argument("files", nargs="+")
    lp.add_argument("--strict", action="store_true", help="fail on warnings too")
    rp = sub.add_parser("replay", help="check one path against a diagram")
    rp.add_argument("model")
    rp.add_argument("steps", nargs="+")
    sub.add_parser("rules", help="list the checker rules")
    a = ap.parse_args(argv)

    if a.cmd == "rules":
        for rid, (sev, title, why) in RULES.items():
            print(f"{rid}  {sev:7}  {title}\n         {why}")
        return 0
    if a.cmd == "replay":
        ok, n, bad = Replayer(load(a.model)).replay(a.steps)
        print("fits the diagram" if ok else f"does NOT fit: problem at step {n + 1} ({bad})")
        return 0 if ok else 1
    failed = False
    for f in a.files:
        issues = check(load(f))
        errors = [i for i in issues if i.severity == "error"]
        print(f"{f}: {len(errors)} errors, {len(issues) - len(errors)} warnings")
        for i in issues:
            print(f"  [{i.severity.upper():7}] {i.rule} {RULES[i.rule][1]}: {i.message}")
        failed |= bool(errors) or (a.strict and bool(issues))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
