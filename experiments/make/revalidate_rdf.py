"""Reproject saved planner records and check every score against the frozen replay.

Use the original replay as immutable input. No model or generator is called.
The output contains the corrected N-Quads, scores, and a per-history audit.
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

from journal import measure as m
from journal import refinement
from journal.common import findings, read, save, table
from rdflib import RDF, Dataset
from rdflib.namespace import SH

HERE = Path(__file__).parent.resolve()
FROZEN = HERE / "results/confirmation12"


def recheck(args):
    history, source, out = args
    plan = read(history / "profile.json")
    raw = read(history / "schedule.json")
    name = history.name
    stages = [(k, history / k) for k in ("initial", "structural", "model", "revised")]
    for arm in "ABC":
        stages.append((arm, source / "ablation/confirmation" / arm / name / "revised"))
    audit = []
    for stage, folder in stages:
        rows = read(folder / "records.json")
        old = read(folder / "scores.json")
        data = m.graph(plan, rows)
        graph = data.graph(m.OBS)
        score = json.loads(json.dumps(m.evaluate(plan, rows, data, raw)))
        trips = len(set(graph.subjects(RDF.type, m.SP.Trip)))
        if score != dict(old, triples=old["triples"] + trips):
            changed = [k for k in score if score[k] != old.get(k)]
            raise ValueError(f"{name}/{stage}: changed fields {changed}")
        if score["shacl"] or not all(
            score["evidence"][k] for k in ("meeting_ok", "trip_ok")
        ):
            raise ValueError(f"Failed validation in {name}/{stage}")
        target = out / name / stage
        save(target / "scores.json", score)
        data.serialize(target / "dataset.nq", format="nquads")
        if stage == "initial":
            orig = Dataset()
            orig.parse(folder / "dataset.nq", format="nquads")
            before = orig.graph(m.OBS)
            if refinement.retrieve(orig, rows) != refinement.retrieve(data, rows):
                raise ValueError(
                    f"{name}: the critic would see different record groups"
                )
            failed = findings(before, m.shapes())
            mismatches = {
                (item[0], item[2])
                for item in failed
                if item[3] == str(SH.DatatypeConstraintComponent)
            }
            expected = {
                (str(t), str(p))
                for t in before.subjects(RDF.type, m.SP.Trip)
                for p in (m.SP.travelDeparture, m.SP.travelReturn, m.SP.destination)
            }
            if mismatches != expected:
                raise ValueError(f"{name}: unexpected datatype findings")
            for identifier in (m.ANN, m.BG, m.PRIVATE):
                if set(orig.graph(identifier)) != set(data.graph(identifier)):
                    raise ValueError(f"{name}: changed {identifier}")
        audit.append(
            {
                "history": name,
                "stage": stage,
                "trips": trips,
                "old_triples": old["triples"],
                "triples": score["triples"],
                "old_datatype_errors": len(mismatches) if stage == "initial" else "",
                "violations": len(score["shacl"]),
                "evidence_preserved": score["evidence"] == old["evidence"],
                "ledger_preserved": score["ledger"] == old["ledger"],
            }
        )
    return audit


def main(source, out, workers):
    for folder in ("report", "scores"):
        for f in (FROZEN / folder).iterdir():
            if (
                f.is_file()
                and (source / folder / f.name).read_bytes() != f.read_bytes()
            ):
                raise ValueError("Frozen replay differs from release: " + f.name)
    histories = sorted((source / "confirmation").glob("*_[SP]_01"))
    if len(histories) != 24:
        raise ValueError("Expected 24 matched histories")
    out.mkdir(exist_ok=False, parents=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows = [
            r
            for result in pool.map(recheck, [(h, source, out) for h in histories])
            for r in result
        ]
    table(out / "validation.csv", rows)
    summary = {}
    for planner in ("S", "P"):
        group = [
            r
            for r in rows
            if r["stage"] == "initial" and f"_{planner}_" in r["history"]
        ]
        summary[planner] = {
            "histories": len(group),
            "trips": sum(r["trips"] for r in group),
            "original_median": median(r["old_triples"] for r in group),
            "corrected_median": median(r["triples"] for r in group),
            "old_datatype_errors": sum(r["old_datatype_errors"] for r in group),
            "corrected_violations": sum(r["violations"] for r in group),
        }
    summary["versions_checked"] = len(rows)
    save(out / "summary.json", summary)
    print(summary)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--workers", type=int, default=3)
    args = p.parse_args()
    main(args.source, args.out, args.workers)
