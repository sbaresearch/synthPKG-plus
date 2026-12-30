"""Recreate the longitudinal table and integrity counts from audited runs."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from longitudinal_design import DEFAULT_CONFIG, folders, load_config, variants
from privpkg.namespaces import NAMED_GRAPHS as NG
from privpkg.namespaces import PRIVPKG as P
from privpkg.namespaces import SCHEMA as S
from rdflib import Dataset

MEASURES = (
    "commute_days",
    "work_in_person",
    "work",
    "work_virtual",
    "education",
    "personal",
    "work_email",
    "meeting_threads",
    "school",
    "direct_minutes_median",
    "salary_median",
    "scholarship_median",
    "pension_median",
    "rent_median",
    "housing_costs_median",
)


def school_day(path, date, until):
    """Read the illustrative journey from the observed graph of the parent."""
    ds = Dataset()
    ds.parse(path, format="nquads")
    graph = ds.graph(NG["observed_pkg"])
    rows = []
    for node, start in graph.subject_objects(S.startDate):
        if not str(start).startswith(date + "T") or str(start)[11:16] > until:
            continue
        purpose = graph.value(node, P.visitPurpose)
        if str(purpose) in {"commute_depart", "commute_arrive"}:
            place = graph.value(node, P.visitedPlace)
            label = str(purpose)
        elif graph.value(node, P.meetingMode):
            place = graph.value(node, S.location)
            label = str(graph.value(node, S.name))
        else:
            continue
        rows.append(
            [str(start), label, str(graph.value(place, S.name)) if place else None]
        )
    return sorted(rows)


def summary(root):
    totals, counts, checks, unaffected = (Counter() for _ in range(4))
    people = []
    snapshot = root / "longitudinal.yaml"
    data = load_config(snapshot if snapshot.exists() else DEFAULT_CONFIG)
    illustration = data.get("illustration")
    for folder in folders(root):
        design, audit, validation = [
            json.loads((folder / f"{stem}.json").read_text())
            for stem in ("design", "audit", "validation")
        ]
        if not validation["conforms"] or validation["violations"]:
            raise ValueError(f"{folder}: SHACL validation failed")
        names = [name for _, name in variants(len(design["changes"]))]
        for version in names:
            digest = hashlib.sha256((folder / f"{version}.nq").read_bytes()).hexdigest()
            if (
                digest != design["variants"][version]["sha256"]
                or audit[version]["failures"]
            ):
                raise ValueError(f"{folder}/{version}: digest or audit failed")
        h = audit["history"]
        counts.update(h["counts"])
        checks.update(h["checks"])
        totals["observed_triples"] += design["variants"]["history"]["observed"]
        totals["conforming_graphs"] += 1
        person = dict(
            id=design["id"],
            country=design["country"],
            seed=design["seed"],
            contexts=design["contexts"],
            graphs=design["variants"],
            records=h["counts"],
            months=h["months"],
            pairs=[],
        )
        for j in range(1, len(names)):
            prior, changed = names[j - 1 : j + 1]
            prior_window = audit[prior]["windows"][j]
            window = h["windows"][j]
            event = design["changes"][j - 1]
            evidence = audit[changed]
            earlier = evidence["earlier_comparison"]
            if any(earlier[k] for k in ("added", "modified", "lost")):
                raise ValueError(f"{folder}: earlier records changed at transition {j}")
            totals["transitions_preserving_earlier_records"] += 1
            for k, v in evidence["unaffected_finances"].items():
                if v["added"] or v["removed"] or not v["control"]:
                    raise ValueError(f"{folder}: unexpected change in {k}")
                unaffected[k] += v["control"]
            if not all(
                prior_window[k] == window[k]
                for k in ("start", "stop_exclusive", "months")
            ):
                raise ValueError(f"{folder}: unmatched windows")
            pair = dict(
                change=event,
                start=window["start"],
                stop_exclusive=window["stop_exclusive"],
                months=window["months"],
                control=prior,
                without_and_with={k: [prior_window[k], window[k]] for k in MEASURES},
                earlier_records=earlier,
                unaffected_finances=evidence["unaffected_finances"],
            )
            person["pairs"].append(pair)
        if (illustration and folder.name == f"long{illustration['profile']:02}"
                and "unchanged" in names):
            person["illustrative_morning"] = {
                version: school_day(folder / f"{version}.nq", str(illustration["date"]), illustration["until"])
                for version in ("unchanged", "history")
            }
        people.append(person)
    return dict(
        totals=totals,
        unchanged_financial_records=unaffected,
        final_record_counts=counts,
        final_audit_checks=checks,
        profiles=people,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(summary(args.root), ensure_ascii=False, sort_keys=True, indent=2))
