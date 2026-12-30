#!/usr/bin/env python3
"""Compare a results file with the paper's expected values, claim by claim.

Prints `PASS|FAIL <id> paper=<v> got=<v>` per claim, a `N/M PASS` summary and a
final v1-style line `PASS|FAIL: <name>  (paper: ..; observed: ..)  [<s>s]`.
Exit 0 when every claim passes, 1 on any FAIL or missing claim.
"""
import argparse
import json
import math
import re
import sys
import time
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

NUMBER = re.compile(r"^(-?\d+(?:\.\d+)?)(\D*)$")
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
MISSING = "<missing>"


WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}


def _text(value):
    if isinstance(value, float) and math.isfinite(value) and value == int(value) and abs(value) < 1e15:
        value = int(value)
    elif isinstance(value, float) and math.isfinite(value):
        value = f"{Decimal(repr(value)):f}"  # no 1e-05 style reprs
    return THOUSANDS.sub("", str(value).strip())


def compare(paper, got):
    """Numbers: round `got` to the decimals printed in the paper. Anything else: exact string."""
    p, g = _text(paper), _text(got)
    if p.lower() in WORDS:  # "three" -> "3"
        p = WORDS[p.lower()]
    elif p.lower() == "none" and NUMBER.match(g):  # numeric "none" means zero
        p = "0"
    pm, gm = NUMBER.match(p), NUMBER.match(g)
    if not (pm and gm) or pm.group(2) != gm.group(2):
        return p == g
    decimals = len(pm.group(1).partition(".")[2])
    value = Decimal(gm.group(1))
    if decimals == 0:  # integer claim: got must be exactly that integer
        return value == Decimal(pm.group(1))
    rounded = value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    if rounded == 0:
        rounded = abs(rounded)  # no "-0.00"
    return f"{rounded:f}" == pm.group(1)


def _actual_value(entry):
    return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--expected", required=True, type=Path)
    ap.add_argument("--actual", required=True, type=Path)
    ap.add_argument("--name", default=None)
    ap.add_argument("--elapsed", type=float, default=None, help="seconds since the script started")
    args = ap.parse_args(argv)
    t0 = time.monotonic()
    name = args.name or args.expected.stem
    expected = json.loads(args.expected.read_text())
    if not expected:
        return _finish(name, 0, 0, args.elapsed, t0, "no expected claims (empty or wrong expected file)")
    try:
        actual = json.loads(args.actual.read_text())
    except (OSError, ValueError) as err:
        for cid, spec in expected.items():
            print(f"FAIL {cid} paper={spec['value']} got={MISSING}")
        return _finish(name, 0, len(expected), args.elapsed, t0, f"cannot read actual file: {err}")
    passed = 0
    for cid, spec in expected.items():
        paper = spec["value"]
        got = _actual_value(actual[cid]) if cid in actual else MISSING
        ok = got != MISSING and compare(paper, got)
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'} {cid} paper={paper} got={got}")
    return _finish(name, passed, len(expected), args.elapsed, t0)


def _finish(name, passed, total, elapsed, t0, problem=None):
    print(f"{passed}/{total} PASS")
    status = "PASS" if total and passed == total else "FAIL"
    secs = elapsed if elapsed is not None else time.monotonic() - t0
    seen = f"{passed}/{total} PASS" + (f"; {problem}" if problem else "")
    print(f"{status}: {name}  (paper: {total} claims; observed: {seen})  [{secs:.0f}s]")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
