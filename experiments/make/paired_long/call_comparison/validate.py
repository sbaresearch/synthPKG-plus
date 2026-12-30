"""Read back both alternatives on the same initial graph. Only start dates may differ."""

import gc
import os
from pathlib import Path

from longitudinal_audit import audit
from longitudinal_run import check
from paired_long.base import ID, NG, ROOT, read, save
from paired_long.expanded.prepare import sha
from paired_long.full.evidence import call_windows, load, overlaps


def dates(f):
    records = {}
    with f.open("rb") as lines:
        for line in lines:
            if b"_call_" in line and b"/startDate>" in line:
                n, p, o = line.split(b" ", 2)
                if p == b"<https://schema.org/startDate>":
                    key = n[1:-1].decode()
                    assert key not in records
                    records[key] = line
    return records


def materialize(src, dst, original, after, rows, method):
    # Compare every changed line even if the file is sorted in a different order.
    old = set()
    new = set()
    for r in rows:
        before = original[r["call"]]
        now = after[r["call"]]
        if r[method] == r["start"]:
            assert before == now
        else:
            assert (
                before.replace(
                    (r["day"] + "T" + r["start"]).encode(),
                    (r["day"] + "T" + r[method]).encode(),
                )
                == now
            )
            old.add(before)
            new.add(now)
    if method == "llm":
        with src.open("rb") as raw, dst.open("wb") as out:
            for row in raw:
                if row in old:
                    row = after[row.split(b" ", 1)[0][1:-1].decode()]
                out.write(row)
    a = set(src.read_bytes().splitlines(keepends=True))
    b = set(dst.read_bytes().splitlines(keepends=True))
    assert a - b == old and b - a == new
    return len(old)


def run(arm):
    p = Path(os.environ["LONG_CALL_INPUT"]) / ID / arm / ID
    out = ROOT / arm
    info = read(out / "baseline.json")
    stats = info["stats"]
    rows = info["rows"]
    src = p / "intermediate.nq"
    origin = dates(src)
    assert len(origin) == stats["calls"]
    records = {}
    for method, nq in [("rule", "nearest.nq"), ("llm", "llm-times-only.nq")]:
        dst = out / nq
        calls = dates(dst if method == "rule" else p / "after.nq")
        assert calls.keys() == origin.keys()
        n = materialize(src, dst, origin, calls, rows, method)
        ds = load(dst)
        g = ds.graph(NG["observed_pkg"])
        pairs = {(c, e) for c, d, s, t, e in overlaps(g)}
        assert pairs == {
            (r["call"], r["event"]) for r in rows if r[method] == r["start"]
        }
        assert len(pairs) == stats[method + "_remaining"]
        assert n + len(pairs) == len(rows)
        moved = {r["call"] for r in rows if r[method] != r["start"]}
        for day, cs in call_windows(g).items():
            for a, b, key in cs:
                if str(key) in moved:
                    assert all(x == key or t <= a - 5 or s >= b + 5 for s, t, x in cs)
        result, _ = audit(ds, read(p / "design.json"), 2)
        sh = check(g)
        assert sh["conforms"] and not result["failures"], (sh, result["failures"])
        records[method] = dict(
            sha256=sha(dst),
            time_edits=n,
            remaining=len(pairs),
            shacl=sh,
            checks=result["checks"],
            failures=result["failures"],
        )
        del ds, g
        gc.collect()
    save(out / "validation.json", records)
    print(
        ID,
        arm,
        "validated",
        [(k, r["time_edits"], r["remaining"]) for k, r in records.items()],
        flush=True,
    )


if __name__ == "__main__":
    for arm in ["Rule", "LLM"]:
        run(arm)
