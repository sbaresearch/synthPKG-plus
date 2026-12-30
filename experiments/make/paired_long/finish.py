"""Write the two snapshots. Audit the exported RDF, including unchanged histories."""

import gc
import hashlib
import sys

from privpkg.generator.main import _KeepBNodeLabels, _write_sorted_nquads
from rdflib import Dataset, Literal, URIRef

from longitudinal_audit import audit
from longitudinal_run import check
from paired_long.activity import apply
from paired_long.base import ID, NG, ROOT, P, S, read, save
from paired_long.measure import extract_changes, snapshot
from paired_long.view import graph


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_body(g, ann, node, old, new):
    (original,) = g.objects(node, P.emailBody)
    if str(original) != old:
        raise ValueError(f"Unexpected draft {node}")
    if old == new:
        return
    if any(
        (m, P.mentionField, P.emailBody) in ann
        for m in ann.subjects(P.mentionSource, node)
    ):
        raise ValueError(f"Edit touches annotated spans in {node}")
    g.set(
        (
            node,
            P.emailBody,
            Literal(new, lang=original.language, datatype=original.datatype),
        )
    )


def materialise(arm):
    from paired_long.text_gate import screen

    folder = ROOT / arm / ID
    screen(folder)
    view = read(folder / "view.json")
    mails = read(folder / "message-review.json")
    calendar = read(folder / "calendar-review.json")
    if set(mails) != {x["id"] for x in view["mail"]} or set(calendar) != {
        "longitudinal"
    }:
        raise ValueError("incomplete review")
    ds = graph(folder)
    g = ds.graph(NG["observed_pkg"])
    ann = ds.graph(NG["benchmark_annotations"])
    nodes = {x["id"]: URIRef(x["iri"]) for x in view["events"]}
    for version in ("before", "after"):
        for m in view["mail"]:
            n = URIRef(m["iri"])
            row = mails[m["id"]]
            assert (n, S.about, nodes[m["meeting"]]) in g
            replace_body(
                g,
                ann,
                n,
                m["body"] if version == "before" else row["before"],
                row[version],
            )
        if version == "after":
            changes = apply(g, ann, read(ROOT / "environment.json"), view, calendar)
            save(folder / "calendar-applied.json", changes)
        _write_sorted_nquads(ds, folder / (version + ".nq"))
    del ds, g, ann
    gc.collect()


def validate(arm):
    folder = ROOT / arm / ID
    view = read(folder / "view.json")
    mails = read(folder / "message-review.json")
    spec = read(folder / "design.json")
    out = {}
    for version in ("before", "after"):
        path = folder / (version + ".nq")
        ds = Dataset()
        ds.parse(path, format="nquads", bnode_context=_KeepBNodeLabels())
        g = ds.graph(NG["observed_pkg"])
        for m in view["mail"]:
            assert (
                str(g.value(URIRef(m["iri"]), P.emailBody)) == mails[m["id"]][version]
            )
        facts, rows = audit(ds, spec, len(spec["changes"]))
        del rows
        stats = {str(gr.identifier): len(gr) for gr in ds.graphs() if len(gr)}
        evidence = snapshot(
            g,
            ds.graph(NG["benchmark_annotations"]),
            view,
            read(ROOT / "environment.json"),
            folder,
            version,
        )
        result = check(g)
        out[version] = dict(
            sha256=digest(path),
            graphs=stats,
            shacl=result,
            behavioural=evidence,
            checks=facts["checks"],
            months=facts["months"],
            failures=facts["failures"],
        )
        print(arm, version, result["violations"], facts["failures"], flush=True)
        save(folder / "snapshot-audit.json", out)
        del ds, g
        gc.collect()
    extract_changes(folder, read(ROOT / "environment.json"), view)
    before = set((folder / "before.nq").read_text().splitlines())
    after = set((folder / "after.nq").read_text().splitlines())
    diff = dict(removed=sorted(before - after), added=sorted(after - before))
    activity_fields = sum(
        t.get("fields", 0) for t in read(folder / "calendar-applied.json")
    )
    assert (
        len(diff["removed"])
        == len(diff["added"])
        == activity_fields + sum(x["before"] != x["after"] for x in mails.values())
    )
    if not activity_fields:
        assert all(f"<{P.emailBody}>" in t for t in diff["removed"] + diff["added"])
    save(folder / "snapshot-diff.json", diff)
    assert all(x["shacl"]["conforms"] and not x["failures"] for x in out.values())


if __name__ == "__main__":
    for arm in sys.argv[1:]:
        materialise(arm)
        validate(arm)
