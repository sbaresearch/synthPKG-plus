"""Validation of dated history files, independent of cohort sampling."""
import argparse
import json
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from cohort_generate import stamp,digest
from cohort_link import sources, OBS, NG
from longitudinal_run import check, write
from privpkg.offline import activate
from rdflib import Graph


def validate(folder):
    activate()
    tic, cpu = time.perf_counter(), time.process_time()
    receipt = json.loads((folder/"receipt.json").read_text())
    path = folder/"history.nq"
    assert digest(path) == receipt["sha256"]
    data = b"\n".join(line[:-len(OBS)]+b" ." for line in path.read_bytes().splitlines() if line.endswith(OBS))
    obs = Graph().parse(data=data,format="nt")
    assert len(obs) == receipt["named_graph_sizes"]["observed_pkg"]
    from cohort_views import add_view
    add_view(folder,obs)
    result = check(obs)
    result.update(id=folder.name,wall_s=time.perf_counter()-tic,cpu_s=time.process_time()-cpu)
    write(folder/"validation.json",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--workers",type=int,required=True)
    args = parser.parse_args()
    activate()
    started, tic = stamp(), time.perf_counter()
    _, folders = sources(args.out)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = []
        for v in pool.map(validate,folders):
            rows.append(v)
            print(v["id"],v["violations"],flush=True)
    write(args.out/"validation-run.json",dict(started_utc=started,finished_utc=stamp(),workers=args.workers,
          wall_s=time.perf_counter()-tic,task_cpu_s=sum(x["cpu_s"] for x in rows),profiles=len(rows),
          conforms=sum(x["conforms"] for x in rows),violations=sum(x["violations"] for x in rows),
          scope=("Individual observed views including all social additions and related event and place records."
                 if (args.out/"social-policy.yaml").exists() else "Observed graph of each individual before adding the shared meeting layer.")))
if __name__=="__main__":
    main()
