"""Materialise both snapshots, then reread N-Quads for SHACL, links and quantitative checks."""

import collections
import gc
from datetime import date, datetime

from longitudinal_audit import THREAD, audit
from longitudinal_run import check
from paired_long.activity import literal_like, proposals, propose_changes
from paired_long.base import ID, NG, ROOT, P, S, read, save
from paired_long.expanded.behaviour import free, timing
from paired_long.expanded.communication import documents
from paired_long.expanded.prepare import OLD, sha
from paired_long.finish import replace_body
from paired_long.measure import extract_changes, snapshot
from paired_long.review import groups
from paired_long.view import graph
from privpkg.generator.main import _write_sorted_nquads
from privpkg.namespaces import LLMP
from rdflib import RDF, XSD, Literal, URIRef


def add_message(g, ann, node, meeting, subject, body, day, kind, language="en"):
    assert not any(g.triples((node, None, None)))
    (sender,) = g.objects(meeting, S.organizer)
    (owner,) = g.subjects(RDF.type, LLMP.LLMPersona)
    from rdflib.namespace import FOAF

    (name,) = g.objects(sender, FOAF.name)
    string = lambda t: Literal(str(t), datatype=XSD.string)
    g.add((owner, P.hasEmailThread, node))
    for prop, value in [
        (RDF.type, THREAD),
        (RDF.type, S.EmailMessage),
        (S.genre, string(kind)),
        (S.sender, sender),
        (S.recipient, owner),
        (S.name, Literal(subject, lang=language)),
        (S.dateCreated, Literal(date.fromisoformat(day))),
        (P.messageCount, Literal(1)),
        (P.emailBody, Literal(body, lang=language)),
        (P.senderName, string(name)),
        (P.involvesEntity, sender),
        (P.emailCategory, string("personal" if kind == "reconnection" else "work")),
        (S.about, meeting),
    ]:
        g.add((node, prop, value))
    z = URIRef(str(node) + "_sender")
    for prop, value in [
        (RDF.type, P.Mention),
        (P.mentionField, P.senderName),
        (P.mentionMode, string("deterministic")),
        (P.mentionSource, node),
        (P.mentionsEntity, sender),
        (P.surfaceForm, string(name)),
    ]:
        ann.add((z, prop, value))


def activity(g, ann, v, e, review):
    grouped, _ = groups(v, e)
    busy = {d: [list(x) for x in rows] for d, rows in v["busy"].items()}
    report = []
    for group, opts in proposals(review).items():
        r = dict(group=group, options=sorted(opts), applied=False)
        report.append(r)
        try:
            if len(opts) != 1:
                raise ValueError("conflicting options")
            action = next(iter(opts))
            xs = grouped[group]
            if action.startswith("time="):
                if action not in timing(xs, v):
                    raise ValueError("ineligible time")
                newhm = action.split("=")[1]
                subs = []
                for x in xs:
                    node = URIRef(x["iri"])
                    if any(g.subjects(S.about, node)) or any(
                        ann.subjects(P.mentionSource, node)
                    ):
                        raise ValueError("dependent text, visit or mention")
                    start = datetime.fromisoformat(x["start"][:11] + newhm)
                    if not free(x, start, busy):
                        raise ValueError("overlap after other edits")
                    end = start + (
                        datetime.fromisoformat(x["end"])
                        - datetime.fromisoformat(x["start"])
                    )
                    for prop, t in ((S.startDate, start), (S.endDate, end)):
                        (old,) = g.objects(node, prop)
                        subs.append(
                            (g, node, prop, old, literal_like(t.isoformat(), old))
                        )
            else:
                subs = propose_changes(g, ann, e, xs, action, busy)
        except (ValueError, KeyError) as err:
            r["reason"] = str(err)
            continue
        for gr, n, p, a, b in subs:
            gr.remove((n, p, a))
            gr.add((n, p, b))
        if action.startswith("time="):
            for x in xs:
                for val in busy[x["start"][:10]]:
                    if val[2] == x["id"]:
                        val[:2] = [
                            str(g.value(URIRef(x["iri"]), prop))
                            for prop in (S.startDate, S.endDate)
                        ]
        r.update(applied=True, events=[x["id"] for x in xs], fields=len(subs))
    return report


def put(folder, v, e):
    ds = graph(folder)
    g = ds.graph(NG["observed_pkg"])
    a = ds.graph(NG["benchmark_annotations"])
    texts = read(folder / "text.json")
    m = {x["id"]: x for x in v["mail"]}
    events = {x["id"]: x for x in v["events"]}
    facts = documents(v, e)
    assert facts == read(folder / "facts.json")
    expected = {}
    for k, t in texts.items():
        ref = m[t["parent"]]
        inv = t["kind"] == "invitation"
        meeting = events[ref["meeting"]]
        ev = URIRef(meeting["iri"])
        node = URIRef(ref["iri"] + ("_invitation" if inv else ""))
        when = facts[t["parent"]]["invitation_date" if inv else "followup_date"]
        expected[k] = dict(iri=str(node), event=str(ev), day=when, kind=t["kind"])
        if inv:
            add_message(
                g,
                a,
                node,
                ev,
                "Invitation: " + meeting["subject"],
                t["before"],
                when,
                "invitation",
            )
        else:
            replace_body(g, a, node, ref["body"], t["before"])
    _write_sorted_nquads(ds, folder / "before.nq")
    for k, t in texts.items():
        replace_body(g, a, URIRef(expected[k]["iri"]), t["before"], t["after"])
    applied = activity(g, a, v, e, read(folder / "calendar-review.json"))
    save(folder / "calendar-applied.json", applied)
    trace = read(folder / "continuity.json")["trace"]
    for i, r in enumerate(trace):
        if not r["approved"]:
            continue
        original = events[r["anchor"]]
        ev = URIRef(original["iri"])
        contact = URIRef(
            e["contexts"][original["phase"]]["registry"][r["contact"]]["uri"]
        )
        if g.value(ev, S.organizer) != contact:
            r["rejected"] = "supporting contact changed"
            continue
        if (
            original["start"][:10] >= e["contexts"][r["phase"]]["start"]
            or r["date"] <= original["start"][:10]
        ):
            r["rejected"] = "invalid temporal ordering"
            continue
        node = URIRef(str(ev) + "_reconnect_" + str(i))
        # Unlabelled text allows the model to write in the locale language.
        add_message(
            g, a, node, ev, r["subject"], r["body"], r["date"], "reconnection", None
        )
        r["applied"] = True
        expected["r" + str(i)] = dict(
            iri=str(node),
            event=str(ev),
            day=r["date"],
            kind="reconnection",
            body=r["body"],
        )
    save(folder / "correspondence.json", expected)
    save(folder / "continuity-applied.json", trace)
    _write_sorted_nquads(ds, folder / "after.nq")


def validate(folder, v, e, version):
    from privpkg.generator.main import _KeepBNodeLabels
    from rdflib import Dataset

    path = folder / (version + ".nq")
    ds = Dataset()
    ds.parse(path, format="nquads", bnode_context=_KeepBNodeLabels())
    g = ds.graph(NG["observed_pkg"])
    ann = ds.graph(NG["benchmark_annotations"])
    messages = read(folder / "correspondence.json")
    texts = read(folder / "text.json")
    tally = collections.Counter()
    for k, m in messages.items():
        n = URIRef(m["iri"])
        ev = URIRef(m["event"])
        if m["kind"] == "reconnection" and version == "before":
            assert not any(g.triples((n, None, None)))
            continue
        (target,) = g.objects(n, S.about)
        (sender,) = g.objects(n, S.sender)
        assert ev == target and sender == g.value(ev, S.organizer)
        assert str(g.value(n, S.dateCreated)) == m["day"]
        assert (m["day"] < str(g.value(ev, S.startDate))[:10]) == (
            m["kind"] == "invitation"
        )
        assert str(g.value(n, P.emailBody)) == (
            m["body"] if "body" in m else texts[k][version]
        )
        (mention,) = [
            a
            for a in ann.subjects(P.mentionSource, n)
            if ann.value(a, P.mentionField) == P.senderName
        ]
        assert ann.value(mention, P.mentionsEntity) == sender and str(
            ann.value(mention, P.surfaceForm)
        ) == str(g.value(n, P.senderName))
        tally[m["kind"]] += 1
    design = read(folder / "design.json")
    facts, rows = audit(ds, design, len(design["changes"]))
    del rows
    out = snapshot(g, ann, v, e, folder, version)
    sh = check(g)
    print(
        ID,
        folder.parent.name,
        version,
        "SHACL",
        sh["violations"],
        "failures",
        str(facts["failures"])[:240],
        tally,
        flush=True,
    )
    stats = dict(
        sha256=sha(path),
        shacl=sh,
        checks=facts["checks"],
        failures=facts["failures"],
        behavioural=out,
        verified_messages=tally,
        counts={str(x.identifier): len(x) for x in ds.graphs()},
    )
    save(folder / (version + "-audit.json"), stats)
    assert sh["conforms"] and not facts["failures"] and not out["overlaps"]
    return stats


def run(arm):
    folder = ROOT / arm / ID
    src = OLD / ID / arm / ID
    env = read(ROOT / "environment.json")
    v = read(folder / "view.json")
    b = read(ROOT / "baseline.json")
    assert (
        env == read(OLD / ID / "environment.json")
        and v == read(src / "view.json")
        and env["seed"] == b["persona_seed"]
    )
    for name in ("history.nq", "unchanged.nq", "first_only.nq"):
        assert sha(folder / name) == b["old_graphs"][arm][name], name
    put(folder, v, env)
    gc.collect()
    stats = {}
    for ver in ["before", "after"]:
        stats[ver] = validate(folder, v, env, ver)
        gc.collect()
    extract_changes(folder, env, v)
    save(folder / "snapshot-audit.json", stats)
    before, after = [
        set((folder / (s + ".nq")).read_text().splitlines())
        for s in ("before", "after")
    ]
    added, removed = after - before, before - after
    save(
        folder / "snapshot-diff.json",
        dict(added=sorted(added), removed=sorted(removed)),
    )
    assert not any(
        str(x) in t
        for t in added | removed
        for x in (NG["private_truth"], NG["background_kg"])
    )
    count = sum(
        q.get("fields", 0) for q in read(folder / "calendar-applied.json")
    ) + sum(k["before"] != k["after"] for k in read(folder / "text.json").values())
    assert len(removed) == count and len(added) == count + 20 * stats["after"][
        "verified_messages"
    ].get("reconnection", 0)


if __name__ == "__main__":
    for a in ["Rule", "LLM"]:
        run(a)
