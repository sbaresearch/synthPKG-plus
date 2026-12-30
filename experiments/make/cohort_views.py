"""Reconstruct local observed graph views after linking, directly from emitted RDF.

Each personal history keeps its original statements. Add outgoing calendar and
record links, their objects, and referenced meetings and sites. Never merge
private facts, annotations or a different person's entire timeline.
"""

from pathlib import Path
import json
from rdflib import Dataset, Graph, URIRef
from cohort_link import NG, OBS, P, S, sources
from cohort_generate import digest
from longitudinal_run import write


def add_view(folder, g):
    if (folder.parent / "social-policy.yaml").exists():
        data = folder / "social.nt"
        if (
            digest(data)
            != json.loads((folder.parent / "view-checks.json").read_text())[folder.name]
        ):
            raise ValueError(f"Stale social data: {folder.name}")
        if data.stat().st_size:
            g.parse(data=data.read_bytes(), format="nt")


def prepare(root):
    _, folders = sources(root)
    if digest(root / "links.nq") != json.loads((root / "link-run.json").read_text())["sha256"]:
        raise ValueError("Invalid links")
    dataset = Dataset()
    dataset.parse(root / "links.nq", format="nquads")
    links = dataset.graph(NG["observed_pkg"])
    people = {URIRef(json.loads((f / "plan.json").read_text())["uri"]): f for f in folders}
    events = set(links.objects(None, P.hasEvent))
    places = set(links.objects(None, P.visitedPlace))
    wanted = {x.n3().encode() for x in events | places}
    base = Graph()
    for folder in folders:
        # Project the public facts needed for shared meetings and venue checks.
        with (folder / "history.nq").open("rb") as f:
            rows = [
                l[: -len(OBS) - 1] + b" ."
                for l in f
                if l.endswith(OBS + b"\n") and l.partition(b" ")[0] in wanted
            ]
        if rows:
            base.parse(data=b"\n".join(rows), format="nt")
    for e in events:
        if not base.value(e, S.startDate):
            raise ValueError(f"Unresolved meeting: {e}")
    checks = {}
    covered = set()
    added = set(links)
    for person, folder in people.items():
        subset = Graph()
        nodes = set()
        for triple in links.triples((person, None, None)):
            subset.add(triple)
            nodes.add(triple[2])
        nodes.update(links.subjects(S.attendee, person))
        nodes.update(base.subjects(S.attendee, person))
        for node in nodes:
            for t in links.triples((node, None, None)):
                subset.add(t)
            if node in events:
                for t in base.triples((node, None, None)):
                    subset.add(t)
        for loc in set(subset.objects(None, S.location)) | set(
            subset.objects(None, P.visitedPlace)
        ):
            for t in base.triples((loc, None, None)):
                subset.add(t)
        covered.update(set(subset) & added)
        out = folder / "social.nt"
        out.write_text(
            "".join(sorted(" ".join(term.n3() for term in triple) + " .\n" for triple in subset))
        )
        checks[folder.name] = digest(out)
    if covered != set(links):
        raise ValueError(f"Unassigned social triples: {len(set(links) - covered)}")
    write(root / "view-checks.json", checks)
    print(f"Accounted for all {len(covered)} social triples across {len(checks)} observed views.")


if __name__ == "__main__":
    import sys

    prepare(Path(sys.argv[1]))
