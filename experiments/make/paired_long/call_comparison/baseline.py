"""Match call decisions given the exact saved alternatives. No model or human judgments here."""

import copy
import gc
import os
import time
from pathlib import Path

from paired_long.base import ID, NG, ROOT, P, S, read, save
from paired_long.expanded.prepare import sha
from paired_long.full.apply import apply_one
from paired_long.full.evidence import (
    call_windows,
    clock,
    conflicts,
    gather,
    load,
    overlaps,
    phase,
    val,
)
from privpkg.generator.main import _write_sorted_nquads
from rdflib import URIRef


def minute(x):
    h, m = map(int, x.split(":"))
    return 60 * h + m


def rank_options(start, end, choices, busy):
    length = minute(end) - minute(start)
    return sorted(
        (abs(minute(x) - minute(start)), x)
        for x in choices
        if not conflicts(minute(x) - 5, minute(x) + length + 5, busy)
    )


def nearest(start, end, choices, busy):
    # Earlier start wins exact ties. Busy includes earlier allocations on the same day.
    ranked = rank_options(start, end, choices, busy)
    return ranked[0][1] if ranked else start


def run(arm):
    root = Path(os.environ["LONG_CALL_INPUT"]) / ID
    p = root / arm / ID
    out = ROOT / arm
    out.mkdir(exist_ok=True, parents=True)
    e = read(root / ("planning-context.json" if arm == "LLM" else "environment.json"))
    a = read(p / "final-audit.json")
    assert a["before_conflicts"] == a["intermediate_conflicts"]
    source = p / "intermediate.nq"
    assert sha(source) == read(p / "intermediate-audit.json")["sha256"]
    assert sha(p / "after.nq") == a["sha256"]
    graph = load(source)
    g = graph.graph(NG["observed_pkg"])
    summary, idx, busy = gather(graph, e)
    original = {
        str(n): (day, clock(start), clock(end))
        for day, cs in call_windows(g).items()
        for start, end, n in cs
    }
    assert len(original) == sum(len(cs) for cs in call_windows(g).values())
    freeze = copy.deepcopy(busy)
    index = {v["nodes"][0]: (k, v) for k, v in idx.items() if v["kind"] == "call"}
    stored = read(p / "cross-input.json")["items"]
    assert {k: r for k, r in stored.items() if r["kind"] == "call"} == dict(
        index.values()
    )
    moved = {
        stored[r["key"]]["nodes"][0]: r
        for r in read(p / "cross-applied.json")
        if r["applied"] and r["action"] == "time"
    }
    assert moved.keys() <= index.keys()
    found = overlaps(g)
    assert found == set(map(tuple, a["intermediate_conflicts"]))
    assert len(found) == len({r[0] for r in found})
    assert index.keys() <= {x[0] for x in found}
    assert {x[0] for x in found} - moved.keys() == {x[0] for x in a["final_conflicts"]}
    # Confirm the existing LLM edits against serialized RDF, independently of the reviewer.
    observed = {}
    with (p / "after.nq").open("rb") as f:
        for line in f:
            if b"_call_" in line and b"/startDate>" in line:
                sub, pred, obj = line.split(b" ", 2)
                if sub[1:-1].decode() in original:
                    observed[sub[1:-1].decode()] = obj[1:17].decode()
    for n, (day, start, end) in original.items():
        assert observed[n] == day + "T" + moved.get(n, {}).get("after", start), (
            n,
            observed.get(n),
        )
    rows = []
    for n, day, es, et, event in sorted(found, key=lambda r: (original[r[0]], r[0])):
        date, start, end = original[n]
        assert day == date
        c = URIRef(n)
        ev = URIRef(event)
        role = next(
            (
                x["role"]
                for x in e["contexts"][phase(e, day)]["registry"].values()
                if x["uri"] == str(g.value(c, P.callWith))
            ),
            "other",
        )
        direction = val(g, c, P.callDirection)
        title = val(g, ev, S.name) or val(g, ev, P.kind) or "scheduled event"
        cat = val(g, ev, P.eventCategory) or "other"
        if val(g, ev, S.medicalSpecialty):
            title = "medical appointment"
            cat = "medical"
        choices = []
        key = ""
        if n in index:
            key, x = index[n]
            assert x["data"][:5] == [day, start, end, role, direction]
            choices = x["data"][-1]
        day_events = sorted(
            [[clock(s), clock(t), l] for s, t, l in freeze[day] if l != "call"]
        )
        rows.append(
            dict(
                person=ID,
                planner=arm,
                call=n,
                day=day,
                role=role,
                direction=direction,
                seconds=int(float(val(g, c, P.callDuration))),
                start=start,
                end=end,
                category=cat,
                event=event,
                title=title,
                activity_start=es,
                activity_end=et,
                choices=choices,
                calendar=day_events,
                phase=phase(e, day),
                key=key,
                llm=moved.get(n, {}).get("after", start),
            )
        )
    # Time the decision and allocation step separately from RDF loading and writing.
    then = time.perf_counter()
    for r in rows:
        d = r["day"]
        s = r["start"]
        end = r["end"]
        choice = r["choices"]
        ranked = rank_options(s, end, choice, busy[d])
        r["rule"] = ranked[0][1] if ranked else s
        r["nearest_tie"] = len(ranked) > 1 and ranked[0][0] == ranked[1][0]
        r["same_distance"] = abs(minute(r["llm"]) - minute(s)) == abs(
            minute(r["rule"]) - minute(s)
        )
        if r["rule"] != s:
            at = minute(r["rule"])
            busy[d].append((at, at + minute(end) - minute(s), "revised call"))
    elapsed = time.perf_counter() - then
    for r in rows:
        if r["rule"] == r["start"]:
            continue
        result = apply_one(
            graph, e, stored, freeze, dict(key=r["key"], action="time", value=r["rule"])
        )
        assert result["before"] == r["start"] and result["after"] == r["rule"]
    current = overlaps(g)
    assert current <= found
    assert {x[0] for x in current} == {
        r["call"] for r in rows if r["rule"] == r["start"]
    }
    _write_sorted_nquads(graph, out / "nearest.nq")
    stats = dict(
        person=ID,
        planner=arm,
        profile=e["contexts"][0]["template"],
        country=e["country"],
        seed=e["seed"],
        calls=len(original),
        overlaps=len(rows),
        with_slots=len(index),
        rule_remaining=len(current),
        llm_remaining=len(a["final_conflicts"]),
        identical=sum(r["rule"] == r["llm"] for r in rows),
        allocation_seconds=elapsed,
        source_sha=sha(source),
        nearest_sha=sha(out / "nearest.nq"),
        llm_source_sha=a["sha256"],
    )
    profile = dict(
        country=e["country"],
        age_at_start=e["age_at_start"],
        phases=[
            {k: x[k] for k in ["start", "role", "home", "work_mode", "transition"]}
            for x in e["contexts"]
        ],
    )
    save(out / "baseline.json", dict(stats=stats, rows=rows, profile=profile))
    print(
        arm,
        "overlaps",
        len(rows),
        "remaining",
        len(current),
        stats["llm_remaining"],
        "same",
        stats["identical"],
        flush=True,
    )


if __name__ == "__main__":
    for arm in ["Rule", "LLM"]:
        run(arm)
        gc.collect()
