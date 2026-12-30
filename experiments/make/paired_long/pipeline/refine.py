"""Apply the supported model edits. Re-read all exports, preserving rejected decisions."""

import gc
import sys
import time
from collections import Counter
from datetime import timedelta

from longitudinal_audit import audit
from longitudinal_run import check
from paired_long.base import ID, NG, ROOT, P, S, read, save
from paired_long.expanded.prepare import sha
from paired_long.full.evidence import gather, load, overlaps, val
from paired_long.pipeline.edits import apply
from privpkg.generator.call_schedule import occupied, point
from privpkg.generator.main import _write_sorted_nquads
from privpkg.namespaces import LLMP
from rdflib import RDF, URIRef
from rdflib.namespace import FOAF


def collisions(g):
    (me,) = g.subjects(RDF.type, LLMP.LLMPersona)
    busy = occupied(g, me)
    seen = Counter()
    calls = 0
    for n in sorted(g.objects(me, P.hasCall), key=str):
        s = point(g, n, S.startDate)
        t = s + timedelta(seconds=int(g.value(n, P.callDuration)))
        for left, right, kind in busy[s.date()]:
            if s < right and left < t:
                seen[kind] += 1
        busy[s.date()].append((s, t, "call"))
        calls += 1
    return dict(
        calls=calls,
        activity=seen["activity"],
        journey=seen["journey"],
        other_calls=seen["call"],
    )


def invariants(ds):
    g = ds.graph(NG["observed_pkg"])
    ann = ds.graph(NG["benchmark_annotations"])
    out = Counter()
    for m in g.subjects(P.emailCategory, None):
        ev = g.value(m, S.about)
        c = g.value(m, S.sender)
        if ev is None or c is None or val(g, ev, P.eventCategory) != "personal":
            continue
        if (ev, S.attendee, c) not in g:
            out["sender_not_attendee"] += 1
        if val(g, c, FOAF.name) != val(g, m, P.senderName):
            out["wrong_name"] += 1
        for a in ann.subjects(P.mentionSource, m):
            if ann.value(a, P.mentionField) == P.senderName:
                if ann.value(a, P.mentionsEntity) != c or val(
                    ann, a, P.surfaceForm
                ) != val(g, m, P.senderName):
                    out["mention_mismatch"] += 1
    return out


def call_sources(p):
    # Always preserve the clock and duration of every telephone call through the LLM stages.
    data = {}
    with p.open("rb") as f:
        for row in f:
            if b"_call_" in row and (
                b"/callDuration>" in row
                or b"/startDate>" in row
                or b"/callWith>" in row
                or b"/callDirection>" in row
            ):
                s, prop, x = row.split(b" ", 2)
                data[s, prop] = x
    return data


def run(arm):
    p = ROOT / arm / ID
    if "--wait" in sys.argv:
        for _ in range(1400):
            if (p / "review-output.json").exists():
                break
            time.sleep(1)
    design = read(p / "design.json")
    review = read(p / "review-output.json")
    assert review["sha256"] == sha(p / "intermediate.nq")
    inputs = read(p / "review-input.json")
    env = read(ROOT / ("planning-context.json" if arm == "LLM" else "environment.json"))
    ds = load(p / "intermediate.nq")
    g = ds.graph(NG["observed_pkg"])
    initial = collisions(g)
    links = invariants(ds)
    _, _, busy = gather(ds, env)
    ops = []
    used = set()
    for j, x in enumerate(review["proposal"]["edits"]):
        r = dict(x, seq=j, applied=False)
        ops.append(r)
        try:
            token = (
                x["key"],
                x["old"] if x["action"] == "companion" else "",
                x["day"] if x["action"] == "routine" else "",
            )
            if token in used:
                raise ValueError("duplicate or conflicting edit")
            decision = apply(ds, env, inputs["items"], busy, r)
            used.add(token)
            r.update(decision, applied=True)
        except (ValueError, TypeError, KeyError, OverflowError) as err:
            r.update(veto=str(err))
    save(p / "decisions.json", ops)
    tmp = p / "candidate.nq"
    _write_sorted_nquads(ds, tmp)
    del ds, g
    gc.collect()
    # Verify materialized changes against the graph on disk.
    ds = load(tmp)
    g = ds.graph(NG["observed_pkg"])
    final = collisions(g)
    sh = check(g)
    stats, _ = audit(ds, design, len(design["changes"]))
    after_links = invariants(ds)
    events = set(overlaps(g))
    recorded = {
        str(k): len(ds.graph(v)) for k, v in NG.items() if isinstance(v, URIRef)
    }
    del ds, g
    gc.collect()
    a = call_sources(p / "before.nq")
    b = call_sources(tmp)
    assert a == b
    before = set((p / "intermediate.nq").read_bytes().splitlines())
    after = set(tmp.read_bytes().splitlines())
    diff = after ^ before
    assert all(
        b"/graph/observed_pkg>" in x or b"/graph/benchmark_annotations>" in x
        for x in diff
    )
    report = dict(
        sha256=sha(tmp),
        shacl=sh,
        checks=stats["checks"],
        failures=stats["failures"],
        before=initial,
        after=final,
        overlaps_including_travel=len(events),
        sender_issues_before=links,
        sender_issues_after=after_links,
        changes=dict(added=len(after - before), removed=len(before - after)),
        counts=recorded,
    )
    save(p / "final-audit.json", report)
    assert sh["conforms"] and not stats["failures"] and not (after_links - links)
    assert final["calls"] == initial["calls"] and all(
        final[k] <= initial[k] for k in ("activity", "journey", "other_calls")
    )
    assert bool(diff) == any(x["applied"] for x in ops)
    tmp.replace(p / "after.nq")
    print(
        ID,
        arm,
        initial,
        "edits",
        Counter(x["action"] for x in ops if x["applied"]),
        "rejected",
        Counter(x["veto"] for x in ops if not x["applied"]),
        flush=True,
    )


if __name__ == "__main__":
    for arm in ["Rule", "LLM"]:
        run(arm)
        gc.collect()
