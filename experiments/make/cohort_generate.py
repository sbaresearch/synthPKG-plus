"""Generate one dated dataset per person from one locked, reproducible cohort draw."""
import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import yaml
from cohort_design import sample, read
from longitudinal_design import specification
from longitudinal_run import write
from privpkg.generator.longitudinal import plan, NG
from privpkg.generator.main import _write_sorted_nquads
from privpkg.offline import activate
from privpkg.generator.record_choices import load_catalog, CATALOG

STUDY = Path(__file__).resolve().parent
PKG = STUDY.parents[1] / "privpkg"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    paths = [STUDY/name for name in ("longitudinal_design.py", "longitudinal_run.py",
                                     "cohort_design.py", "cohort_generate.py")]
    paths += [p for p in PKG.rglob("*") if p.is_file() and p.suffix in {".yaml", ".json", ".py", ".ttl", ".txt"}]
    return {str(p.relative_to(STUDY.parent)):digest(p) for p in sorted(paths)}


def stamp():
    return datetime.now(timezone.utc).isoformat()


def generate(data, root, i):
    activate()
    tic, cpu = time.perf_counter(), time.process_time()
    p, changes = specification(i, data)
    h = plan(p, changes)
    base = h.contexts[0].state.backbone
    profile = dict(id=p.id, uri=str(h.person), locale=p.country_code, template=p.archetype,
                   seed=p.seed, age=p.age, start=h.contexts[0].start, end=h.end,
                   contexts=[dict(start=c.start, change=c.kind, employer=c.persona.employer,
                             occupation=c.persona.job_title, mode=c.persona.work_mode,
                             city=c.persona.city, home=c.persona.home_city, home_number=c.home,
                             job_number=c.occupation, template=c.persona.archetype,
                             housing=c.persona.generation_config.timeline["housing_tenure"])
                             for c in h.contexts],
                   trips=[dict(id=str(t.iri),purpose=t.purpose) for t in base.trips],
                   hobbies=[asdict(x) for x in base.life_plan.hobbies],
                   memberships=[asdict(x) for x in base.life_plan.memberships],
                   periods=p.generation_config.timeline.get("dated_periods", []))
    dest = root / p.id
    dest.mkdir(exist_ok=True)
    write(dest/"plan.json", profile)
    ds, stats = h.render(choice_catalog=load_catalog(root/"record_choices.yaml"))
    path = dest/"history.nq"
    _write_sorted_nquads(ds, path)
    result = dict(id=p.id, sha256=digest(path), bytes=path.stat().st_size,
                  named_graph_sizes={name:len(ds.graph(g)) for name,g in NG.items() if len(ds.graph(g))},
                  wall_s=time.perf_counter()-tic, cpu_s=time.process_time()-cpu)
    write(dest/"receipt.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, default=CATALOG, help="Optional content catalogue for dated records")
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--resume", action="store_true", help="Retry interrupted shards with unchanged source and inputs")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("Choose a positive worker count")
    activate()
    root = args.out
    root.mkdir(exist_ok=args.resume, parents=True)
    wall, cpu = time.perf_counter(), time.process_time()
    cfg = read(args.config)
    load_catalog(args.catalog)
    run = dict(started_utc=stamp(), workers=args.workers, hostname_omitted=True,
               system=platform.system(), os_release=platform.release(), machine=platform.machine(),
               os_version=platform.mac_ver()[0], logical_cpus=os.cpu_count(), python=platform.python_version(),
               packages={d.name:d.version for d in importlib.metadata.distributions()},
               method="S", narrative="template fallback", llm_model=None,
               api_calls=0, api_cost_usd=0, offline=True, refinement_rounds=0,
               use_osm=False, local_energy_cost_measured=False)
    data, notes = sample(args.config)
    social = PKG/"config"/cfg["linking"]["settings_from"]
    inputs = {"cohort.yaml":args.config.read_bytes(), "record_choices.yaml":args.catalog.read_bytes(), "settings-source.yaml":(args.config.parent/cfg["settings_from"]).read_bytes(),
              "social-settings.yaml":social.read_bytes(),
              "longitudinal.yaml":yaml.safe_dump(data, sort_keys=False, allow_unicode=True).encode(),
              "draws.json":(json.dumps(notes,indent=2,sort_keys=True)+"\n").encode(),
              "source.json":(json.dumps(sources(),indent=2,sort_keys=True)+"\n").encode()}
    for name, raw in inputs.items():
        path = root/name
        if args.resume and (not path.exists() or path.read_bytes()!=raw):
            raise ValueError(f"Different or absent {name}. Use a fresh directory.")
        path.write_bytes(raw)
    run["inputs"] = {name:digest(root/name) for name in inputs}
    run["profiles"] = len(data["profiles"])
    run["setup_wall_s"] = time.perf_counter()-wall
    run["resume"] = args.resume
    audit = root / ("run-"+str(time.time_ns())+".json")
    write(audit, run)
    print("Cohort frozen",run["inputs"]["cohort.yaml"],flush=True)
    indices = []
    for i in range(1,len(data["profiles"])+1):
        dest = root/f"long{i:02}"
        if args.resume and (dest/"receipt.json").exists():
            if digest(dest/"history.nq") != json.loads((dest/"receipt.json").read_text())["sha256"]:
                raise ValueError("Invalid completed file")
        else:
            indices.append(i)
    errors, results = {}, []
    t = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending = {pool.submit(generate,data,root,i):i for i in indices}
        for job in as_completed(pending):
            i = pending[job]
            try:
                receipt = job.result()
                results.append(receipt)
                print(receipt["id"],round(receipt["wall_s"],2),len(results),flush=True)
            except Exception as exc:
                import traceback
                errors[i] = traceback.format_exc()
                print(i, repr(exc), flush=True)
    run.update(executed=len(results), errors=errors, worker_elapsed_s=time.perf_counter()-t,
               finished_utc=stamp(), wall_s=time.perf_counter()-wall, parent_cpu_s=time.process_time()-cpu,
               generation_task_cpu_s=sum(row["cpu_s"] for row in results))
    write(audit, run)
    print("Finished",run["executed"],"histories in",round(run["wall_s"],2),"s",flush=True)
    if errors:
        raise SystemExit("Some histories failed. See run file.")


if __name__=="__main__":
    main()
