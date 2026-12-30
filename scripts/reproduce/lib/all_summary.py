#!/usr/bin/env python3
"""Parse the final `PASS|FAIL|SKIP: <name> (paper: ..; observed: ..) [Ns]` line of each reproduce
script and print the v1-style summary table. Exit 0 ALL PASS, 1 any FAIL, 2 PASS WITH SKIPS.

Usage: all_summary.py FILE...   (each file holds the captured output of one script)
"""
import re
import sys
from pathlib import Path

FINAL = re.compile(r"^(PASS|FAIL|SKIP):\s+(\S+)\s+\(paper:\s*(.*?);\s*observed:\s*(.*)\)\s+\[(\d+)s\]\s*$")


def parse_final(text):
    """Return (status, name, paper, observed, seconds) from the last matching line, or None."""
    for line in reversed(text.splitlines()):
        m = FINAL.match(line.strip())
        if m:
            return m.group(1), m.group(2), m.group(3), m.group(4), int(m.group(5))
    return None


def summarize(rows):
    """rows: list of (name, parsed-or-None). Return (table text, verdict, exit code)."""
    out = ["| result | paper | observed | status | time |", "|---|---|---|---|---|"]
    fails = skips = 0
    for name, p in rows:
        if p is None:
            p = ("FAIL", name, "?", "no final line", 0)
        status, _, paper, observed, secs = p
        fails += status == "FAIL"
        skips += status == "SKIP"
        out.append(f"| {name} | {paper} | {observed} | {status} | {secs}s |")
    total = sum(p[4] for _, p in rows if p)
    if fails:
        verdict, code = f"SOME FAILED ({fails} of {len(rows)})", 1
    elif skips:
        verdict, code = f"PASS WITH SKIPS ({skips} skipped)", 2
    else:
        verdict, code = "ALL PASS", 0
    return "\n".join(out) + f"\n\n{verdict}  [{total}s]", verdict, code


def main(paths):
    rows = [(Path(p).stem, parse_final(Path(p).read_text(errors="replace"))) for p in paths]
    text, _, code = summarize(rows)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
