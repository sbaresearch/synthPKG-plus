"""Generate, save and validate the matched longitudinal study offline."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from longitudinal_design import DEFAULT_CONFIG, load_config, specification, variants
from privpkg.generator.longitudinal import NG, plan
from privpkg.generator.main import _write_sorted_nquads
from privpkg.offline import activate
from pyshacl import validate
from rdflib import RDF, Graph
from rdflib.namespace import SH

HERE = Path(__file__).resolve().parent
SHAPES = HERE.parents[1] / "ontology"


def check(g):
    shapes = Graph()
    for name in ("shapes.ttl", "shapes-venues.ttl", "shapes-timeline.ttl"):
        shapes.parse(SHAPES / name)
    ok, report, _ = validate(g, shacl_graph=shapes, inference="none", inplace=True)
    results = []
    for r in report.subjects(RDF.type, SH.ValidationResult):
        results.append(
            {
                k: str(report.value(r, SH[k]))
                for k in (
                    "sourceShape",
                    "focusNode",
                    "resultPath",
                    "resultMessage",
                    "value",
                )
            }
        )
    return dict(
        conforms=ok,
        violations=len(results),
        messages=Counter(x["resultMessage"] for x in results),
        examples=results[:10],
    )


def write(path, d):
    path.write_text(
        json.dumps(d, indent=2, ensure_ascii=False, default=str, sort_keys=True) + "\n"
    )


def generate(args, *, calendars=None, story=None):
    out, i, data = args
    activate()
    p, changes = specification(i, data)
    dest = out / p.id
    dest.mkdir(exist_ok=True, parents=True)
    ts = perf_counter()
    print("Planning", p.id, flush=True)
    h = plan(p, changes, calendars=calendars, story=story)
    info = dict(
        name=p.name,
        id=p.id,
        age=p.age,
        country=p.country_code,
        seed=p.seed,
        start=h.contexts[0].start,
        end=h.end,
        changes=changes,
        contexts=[],
        variants={},
    )
    for c in h.contexts:
        q = c.persona
        info["contexts"].append(
            dict(
                start=c.start,
                kind=c.kind,
                home=q.home_city,
                city=q.city,
                job=q.job_title,
                template=q.archetype,
                employer=q.employer,
                income_tier=q.income_tier,
                work_mode=q.work_mode if q.employer else None,
                tenure=q.generation_config.timeline["housing_tenure"],
                minutes=q.generation_config.timeline["journey_minutes"],
            )
        )
    for step, version in reversed(list(variants(len(changes)))):
        ds, stats = h.render(step)
        path = dest / (version + ".nq")
        _write_sorted_nquads(ds, path)
        info["variants"][version] = dict(
            quads=sum(len(g) for g in ds.graphs()),
            observed=len(ds.graph(NG["observed_pkg"])),
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            crossing_threads=stats.get("boundary_threads_retained", 0),
            calls={k: v for k,v in stats.items() if k.startswith("calls_")},
        )
        del ds
    write(dest / "design.json", info)
    print("Saved", p.id, round(perf_counter() - ts, 1), flush=True)
    from privpkg.generator.main import _KeepBNodeLabels
    from rdflib import Dataset

    del h
    disk = Dataset()
    disk.parse(dest / "history.nq", format="nquads", bnode_context=_KeepBNodeLabels())
    assert (
        len(disk.graph(NG["observed_pkg"])) == info["variants"]["history"]["observed"]
    )
    result = check(disk.graph(NG["observed_pkg"]))
    write(dest / "validation.json", result)
    print(
        "Validated",
        p.id,
        result["violations"],
        round(perf_counter() - ts, 1),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--check-config", action="store_true", help="Validate inputs without writing graphs")
    parser.add_argument("--cases", nargs="+", type=int, help="One-based profile numbers, default all")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    if not args.check_config and args.out is None:
        parser.error("Provide an output directory or use --check-config")
    activate()
    try:
        data = load_config(args.config)
        cases = args.cases or list(range(1, len(data["profiles"]) + 1))
        if len(set(cases)) != len(cases):
            raise ValueError("Duplicate profile numbers")
        for i in cases:
            try:
                specification(i, data)
            except ValueError as exc:
                raise ValueError(f"Profile {i}: {exc}") from exc
    except (ValueError, OSError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(f"Validated {len(cases)} profiles from {args.config}", flush=True)
    if args.check_config:
        return
    args.out.mkdir(parents=True, exist_ok=True)
    snapshot = args.out / "longitudinal.yaml"
    if snapshot.exists():
        if load_config(snapshot) != data:
            parser.error("Settings have changed. Choose a fresh output directory for this configuration.")
    else:
        if any(args.out.glob("long*/design.json")):
            parser.error("Existing histories have no configuration snapshot. Choose a fresh output directory.")
        snapshot.write_bytes(args.config.read_bytes())
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(generate, [(args.out, i, data) for i in cases]))


if __name__ == "__main__":
    main()
