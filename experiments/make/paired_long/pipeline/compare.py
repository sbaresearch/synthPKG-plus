"""Verify that the change in generation moved call times without changing any other RDF facts."""

import csv
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path


def scan(path):
    by = defaultdict(dict)
    days = defaultdict(list)
    calls = {}
    events = set()
    with path.open("rb") as f:
        for row in f:
            if not row.endswith(b"/observed_pkg> .\n"):
                continue
            n, k, v = row.split(b" ", 2)
            if k.endswith(b"#type>") and v.startswith(b"<https://schema.org/Event>"):
                events.add(n)
            if k.rsplit(b"/", 1)[-1] in (
                b"startDate>",
                b"endDate>",
                b"eventCategory>",
                b"kind>",
                b"callDuration>",
            ):
                by[n][k.rsplit(b"/", 1)[-1][:-1]] = v.split(b'"')[1].decode()
    for n in events:
        z = by[n]
        a = z.get(b"startDate", "")
        b = z.get(b"endDate", "")
        if z.get(b"kind") == "commute" or "T" not in a or "T" not in b:
            continue
        t = datetime.fromisoformat(a[:19])
        end = datetime.fromisoformat(b[:19])
        multi = t.date() != end.date()
        days[t.date()].append((t, end, z.get(b"eventCategory") == "travel" and multi))
    counts = Counter()
    for n, z in by.items():
        if b"callDuration" not in z:
            continue
        t = datetime.fromisoformat(z[b"startDate"][:19])
        end = t + timedelta(seconds=int(z[b"callDuration"]))
        calls[n] = t
        for a, b, trip in days[t.date()]:
            if a < end and t < b:
                counts["trip" if trip else "timed"] += 1
    return calls, counts


def compare(old, new):
    rows = []
    for q in sorted(new.glob("long??/[LR]*/long??/before.nq")):
        prev = old / q.relative_to(new)
        c0, m0 = scan(prev)
        c1, m1 = scan(q)
        c2, m2 = scan(q.with_name("after.nq"))
        assert c0.keys() == c1.keys() and c1 == c2 and c1
        assert all(t.date() == c1[k].date() for k, t in c0.items())
        diff = set(prev.read_bytes().splitlines()) ^ set(q.read_bytes().splitlines())
        rest = [s for s in diff if not (b"_call_" in s and b"/startDate>" in s)]
        assert all(b"/configHash>" in s for s in rest), rest[:1]
        assert len(diff) - len(rest) == 2 * sum(c1[k] != t for k, t in c0.items())
        row = dict(
            person=q.parent.name,
            mode=q.parents[1].name,
            calls=len(c0),
            moved=sum(c1[k] != t for k, t in c0.items()),
            configuration_hash_lines=len(rest),
            old_timed=m0["timed"],
            old_trip=m0["trip"],
            new_timed=m1["timed"],
            new_trip=m1["trip"],
            final_timed=m2["timed"],
            final_trip=m2["trip"],
        )
        rows.append(row)
        print(row, rest[:1], flush=True)
    with (new / "comparison.csv").open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:]))
