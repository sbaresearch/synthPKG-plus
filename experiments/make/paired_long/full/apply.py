"""Apply verified model choices atomically to the RDF dataset. Keep failed attempts."""

import gc
import re
from datetime import timedelta as TD

from longitudinal_audit import audit
from longitudinal_run import check
from paired_long.base import ID, NG, ROOT, P, S, read, save
from paired_long.expanded.prepare import sha
from paired_long.full.evidence import (
    conflicts,
    dt,
    gather,
    load,
    minutes,
    overlaps,
    phase,
    val,
)
from privpkg.generator.main import _write_sorted_nquads
from privpkg.namespaces import LLMP
from rdflib import RDF, XSD, Literal, URIRef


def require(test, reason):
    if not test:
        raise ValueError(reason)


def lit(x, old):
    return Literal(str(x), datatype=old.datatype, lang=old.language)


def text(s):
    return Literal(s, datatype=XSD.string)


def apply_one(ds, env, idx, busy, proposal):
    g = ds.graph(NG["observed_pkg"])
    ann = ds.graph(NG["benchmark_annotations"])
    (me,) = g.subjects(RDF.type, LLMP.LLMPersona)
    k = proposal["key"]
    x = idx[k]
    a = proposal["action"]
    target = proposal["value"].strip()
    nodes = list(map(URIRef, x["nodes"]))
    ctx = x["data"]
    changes = []
    ins = []
    outs = []
    hold = None
    require(
        0 < len(target) <= 110 and not re.search(r"https?://|@\w", target),
        "invalid proposed value",
    )

    def replace(n, p, v):
        (old,) = g.objects(n, p)
        require(v != old, "unchanged")
        changes.append((n, p, old, v))

    if a == "time":
        (n,) = nodes
        day, start, end, role, direction, concurrent, available = ctx
        require(target in available, "unoffered call time")
        t = dt(day + "T" + target)
        m = minutes(t)
        length = minutes(dt(day + "T" + end)) - minutes(dt(day + "T" + start))
        require(not conflicts(m - 5, m + length + 5, busy[day]), "new conflict")
        original = g.value(n, S.startDate)
        require(str(original)[:16] == day + "T" + start, "call source changed")
        replace(n, S.startDate, lit(t.isoformat(), original))
        hold = (day, (m, m + length, "revised call"))
        before = start
        after = target
    elif a == "date":
        (n,) = nodes
        d, cat, name, price, trip, options = ctx
        require(
            target in options and phase(env, d) == phase(env, target), "out of phase"
        )
        require(
            trip[0] < d < trip[1]
            and cat
            not in [
                "streaming",
                "transfer",
                "rent",
                "subscriptions",
                "transport",
                "utilities",
            ],
            "possibly remote payment or boundary date",
        )
        require(
            not any(g.objects(n, P.period))
            and not any(g.objects(n, S.about))
            and "_tx_m" not in str(n),
            "fixed or dependent transaction",
        )
        require(not any(g.subjects(S.about, n)), "purchase has a receipt or visit")
        (old,) = g.objects(n, S.orderDate)
        require(str(old) == d, "unsupported timestamp")
        replace(n, S.orderDate, lit(target, old))
        before = d
        after = target
    elif a == "activity":
        i, title, kind, count, first, last, hours, people = ctx
        require(
            not re.search(
                r"school|child|teacher|medical|doctor|clinic|appointment", title, re.I
            ),
            "protected commitment",
        )
        for n in nodes:
            require(
                val(g, n, P.eventCategory) == "personal" and val(g, n, S.name) == title,
                "inconsistent subject",
            )
            require(
                not any(ann.subjects(P.mentionSource, n))
                and not any(g.value(z, P.emailBody) for z in g.subjects(S.about, n)),
                "dependent mention or message",
            )
            replace(n, S.name, lit(target, g.value(n, S.name)))
        before = title
        after = target
    elif a == "retailer":
        i, seller, cat, count, sample = ctx
        for n in nodes:
            require(
                val(g, n, S.seller) == seller
                and not any(ann.subjects(P.mentionSource, n)),
                "seller evidence",
            )
            replace(n, S.seller, lit(target, g.value(n, S.seller)))
            for z in g.subjects(S.about, n):
                require(
                    not any(ann.subjects(P.mentionSource, z))
                    and not g.value(z, S.sender),
                    "linked sender identity",
                )
                for prop in (S.name, P.emailBody):
                    v = g.value(z, prop)
                    if v and seller in str(v):
                        replace(z, prop, lit(str(v).replace(seller, target), v))
        before = seller
        after = target
    elif a == "drop_guest":
        i, title, kind, count, first, last, hours, people = ctx
        require(
            not re.search(
                r"school|child|teacher|care|medical|appointment", title, re.I
            ),
            "protected participation",
        )
        for n in nodes:
            for c in set(g.objects(n, S.attendee)) - {me}:
                if val(g, c, P.contactRole) != target:
                    continue
                require(
                    not any(ann.subjects(P.mentionSource, n))
                    and not any(g.value(z, P.emailBody) for z in g.subjects(S.about, n))
                    and not g.value(n, S.organizer),
                    "linked mention or organiser",
                )
                outs.extend(
                    (n, p, c) for p in (S.attendee, P.involvesEntity) if (n, p, c) in g
                )
        require(bool(outs), "no matching guest")
        before = target
        after = "no such guest recorded"
    elif a == "add_home":
        day, at, reason, boundary = ctx
        phase_context = env["contexts"][phase(env, day)]
        start = dt(day + "T" + at)
        m = minutes(start)
        duration = proposal.get("duration",45)
        require(10 <= duration <= 180, "invalid duration")
        require(not conflicts(m - 30, m + duration + 30, busy[day]), "insufficient buffer")
        require(
            not any(s <= day <= t for s, t in phase_context["blocked"]), "unavailable"
        )
        homes = [
            n
            for n in set(g.subjects(P.placeType, None))
            if val(g, n, P.placeType) == "home"
            and val(g, n, S.addressLocality) == phase_context["home"]
            and "home_departure" in str(n)
        ]
        require(len(homes) == 1, "ambiguous home")
        home = homes[0]
        ev = URIRef(str(me) + "_extra_" + k)
        vi = URIRef(str(ev) + "_visit")
        require(
            all(not any(g.predicate_objects(n)) for n in (ev, vi)),
            "record already present",
        )
        end = start + TD(minutes=duration)
        ins = [
            (ev, RDF.type, S.Event),
            (me, P.hasEvent, ev),
            (ev, S.name, Literal(target, lang="en")),
            (ev, S.attendee, me),
            (ev, S.location, home),
            (ev, P.eventCategory, text("personal")),
            (ev, P.meetingMode, text("in_person")),
            (vi, RDF.type, P.LocationVisit),
            (me, P.hasLocationVisit, vi),
            (vi, P.visitedPlace, home),
            (vi, S.about, ev),
            (vi, P.visitPurpose, text("scheduled_activity")),
        ]
        ins.extend(
            (n, prop, Literal(t))
            for n in [ev, vi]
            for prop, t in [(S.startDate, start), (S.endDate, end)]
        )
        before = "No activity recorded in this time window"
        after = target
        hold = (day, (m, m + duration, target))
    else:
        raise ValueError("unknown action")
    remove = outs + [(n, p, x) for n, p, x, y in changes]
    add = ins + [(n, p, y) for n, p, x, y in changes]
    require(
        all(triple in g for triple in remove)
        and all(triple not in g for triple in add),
        "stale operation",
    )
    for triple in remove:
        g.remove(triple)
    for triple in add:
        g.add(triple)
    if hold:
        busy[hold[0]].append(hold[1])
    return dict(
        before=before,
        after=after,
        context=ctx,
        records=sorted(set(str(n) for n, _, _ in remove + add)),
        removed=[[t.n3() for t in triple] for triple in remove],
        added=[[t.n3() for t in triple] for triple in add],
    )


def run(arm):
    p = ROOT / arm / ID
    e = read(ROOT / ("planning-context.json" if arm == "LLM" else "environment.json"))
    ds = load(p / "intermediate.nq")
    g = ds.graph(NG["observed_pkg"])
    summary, idx, busy = gather(ds, e)
    old = read(p / "cross-input.json")
    assert set(idx) == {k for k in old["items"] if not k.startswith("H")}
    source = overlaps(g)
    before = load(p / "before.nq")
    original = overlaps(before.graph(NG["observed_pkg"]))
    del before
    gc.collect()
    trace = read(p / "cross-reviewed.json")
    for r in trace:
        r["applied"] = False
        if not r["accepted"]:
            continue
        try:
            result = apply_one(ds, e, old["items"], busy, r)
        except (ValueError, KeyError) as err:
            r["veto"] = str(err)
            continue
        r.update(result, applied=True)
    save(p / "cross-applied.json", trace)
    _write_sorted_nquads(ds, p / "after.nq")
    del ds, g
    gc.collect()
    ds = load(p / "after.nq")
    g = ds.graph(NG["observed_pkg"])
    current = overlaps(g)
    result, _ = audit(ds, read(p / "design.json"), 2)
    sh = check(g)
    report = dict(
        sha256=sha(p / "after.nq"),
        shacl=sh,
        checks=result["checks"],
        failures=result["failures"],
        before_conflicts=sorted(original),
        intermediate_conflicts=sorted(source),
        final_conflicts=sorted(current),
        new_conflicts=sorted(current - source),
        counts={str(x.identifier): len(x) for x in ds.graphs()},
    )
    save(p / "final-audit.json", report)
    print(
        ID,
        arm,
        "applied",
        sum(r["applied"] for r in trace),
        "conflicts",
        len(original),
        len(source),
        len(current),
        "SHACL",
        sh["violations"],
        str(result["failures"])[:200],
        flush=True,
    )
    assert not current - source and sh["conforms"] and not result["failures"]
    # Check identity of private/background graphs and all unedited records.
    lines = lambda name: set((p / name).read_bytes().splitlines())
    mid = lines("intermediate.nq")
    final = lines("after.nq")
    assert all(b"/graph/observed_pkg>" in x for x in final ^ mid)
    assert len(final - mid) == sum(len(r["added"]) for r in trace if r["applied"])
    assert len(mid - final) == sum(len(r["removed"]) for r in trace if r["applied"])


if __name__ == "__main__":
    import time

    for arm in ["Rule", "LLM"]:
        for _ in range(180):
            if (ROOT / arm / ID / "cross-reviewed.json").exists():
                break
            time.sleep(3)
        run(arm)
