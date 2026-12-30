"""Recalculate the two CQ12 rates on a frozen release without regenerating any records."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import yaml
from rdflib import Graph, RDF, URIRef
from rdflib.namespace import SKOS

import cohort_preference as cq12
from privpkg.namespaces import LLMP, NAMED_GRAPHS as NG, PRIVPKG as P


DOMAINS = {"12a": "food", "12b": "entertainment"}


def supported_targets(catalogue):
    """Match the activity and purchase groups used by record_choices.choose."""
    activities = set(catalogue["events"].values()) | set(catalogue["visits"].values())
    purchases = set(catalogue["purchases"].values())
    meals = set()
    if "meals" in activities and "groceries" in purchases:
        for option in catalogue["food"]:
            if option["meal"] and option["item"]:
                meals.update(option["favoured"])
                meals.update(option.get("exclude", []))
    entertainment = {topic for group, topics in catalogue["media"].items()
                     if group in activities & purchases for topic, choices in topics.items() if choices}
    return {"food": meals, "entertainment": entertainment}


def eligible(me, observed, private, targets):
    """Use only the profile and catalogue, independently of any generated choices."""
    def labels(g, prefs):
        return {str(label) for pref in prefs for topic in g.objects(pref, LLMP.preferenceTarget)
                for label in g.objects(topic, SKOS.prefLabel)}
    diets = labels(private, private.objects(me, P.hasDietaryPreference))
    interests = labels(observed, (p for p in observed.objects(me, LLMP.hasInterest)
                                  if (p, RDF.type, P.EntertainmentPreference) in observed))
    return {"food": bool(diets & targets["food"]),
            "entertainment": bool(interests & targets["entertainment"])}


def domain_results(scope, details):
    """Count each eligible person at most once per domain."""
    return {key: {"eligible": scope[domain],
                  "topic_match": details["visible"][domain]["paired"],
                  "criterion_met": details["confirmed"][domain]["paired"] if scope[domain] else None}
            for key, domain in DOMAINS.items()}


def totals(cases):
    out = {}
    for key, domain in DOMAINS.items():
        rows = [case[key] for case in cases.values()]
        selected = [r for r in rows if r["eligible"]]
        out[key] = dict(domain=domain, eligible=len(selected), excluded=len(rows)-len(selected),
                        topic_match=sum(r["topic_match"] for r in selected),
                        criterion_met=sum(r["criterion_met"] for r in selected))
    return out


def projection(lines):
    """Stream the RDF predicates needed for profile eligibility and private attribution."""
    obs = b" <" + str(NG["observed_pkg"]).encode() + b"> .\n"
    priv = cq12.PRIVATE + b"\n"
    shared = {t.n3().encode() for t in (LLMP.preferenceTarget, SKOS.prefLabel)}
    visible = shared | {LLMP.hasInterest.n3().encode()}
    hidden = shared | cq12.HIDDEN
    type_predicate = RDF.type.n3().encode()
    entertainment = P.EntertainmentPreference.n3().encode() + obs
    groups = {obs: bytearray(), priv: bytearray()}
    for line in lines:
        if line.endswith(priv):
            graph, wanted = priv, hidden
        elif line.endswith(obs):
            graph, wanted = obs, visible
        else:
            continue
        _, pred, obj = line.split(b" ", 2)
        if pred in wanted or (pred == type_predicate and obj == entertainment):
            groups[graph].extend(line[:-len(graph)] + b" .\n")
    return tuple(Graph().parse(data=bytes(groups[g]), format="nt") for g in (obs, priv))


def replay(root):
    """Reuse unchanged observed SPARQL rows and verify attribution against frozen RDF."""
    dataset = root/"PKG-100.nq.gz"
    archive = root/"PKG-100-reproduction.zip"
    expected = {r.split()[1]: r.split()[0] for r in (root/"SHA256SUMS").read_text().splitlines() if r.strip()}
    for path in (dataset, archive):
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected[path.name]:
                raise ValueError(f"Checksum mismatch for {path.name}")
    with gzip.open(dataset, "rb") as lines:
        observed, private = projection(lines)
    cases = {}
    with ZipFile(archive) as z:
        catalogue = z.read("reference/record_choices.yaml")
        targets = supported_targets(yaml.safe_load(catalogue))
        plans = sorted(s for s in z.namelist() if s.startswith("reference/long") and s.endswith("/plan.json"))
        for plan in plans:
            directory = plan.rsplit("/", 1)[0]
            key = directory.split("/")[-1]
            me = URIRef(json.loads(z.read(plan))["uri"])
            scope = eligible(me, observed, private, targets)
            evidence = json.loads(z.read(directory+"/responses.json"))["12"]
            if evidence["fields"] != ["domain","topic","label","kind","record","detail","preference"]:
                raise ValueError(f"Unexpected query fields for {key}")
            audit = cq12.score(evidence["rows"], me, private)
            archived = json.loads(z.read(directory+"/preference-audit.json"))
            for check in ("visible", "confirmed"):
                if audit[check] != archived[check]:
                    raise ValueError(f"{key} differs from the original {check} check")
            cases[key] = domain_results(scope, audit)
    if len(cases) != 100:
        raise ValueError("Incomplete PKG-100 reference data")
    return dict(graph_sha256=expected[dataset.name], archive_sha256=expected[archive.name],
                catalogue_sha256=hashlib.sha256(catalogue).hexdigest(),
                people=len(cases), coverage=totals(cases), cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, nargs="?",
                        default=Path(__file__).parent/"results"/"pkg-100-social")
    parser.add_argument("--out", type=Path, help="New evaluation JSON file. Existing files are protected.")
    args = parser.parse_args()
    result = replay(args.release)
    if args.out:
        with args.out.open("x", encoding="utf-8") as out:
            json.dump(result, out, sort_keys=True, indent=2)
            out.write("\n")
    print(json.dumps(result["coverage"], indent=2))
