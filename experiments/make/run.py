"""Offline MAKE pilot runner. Use Python with assertions enabled. No paid calls."""
from pathlib import Path
import argparse, csv, hashlib, json, os, shutil, subprocess, sys, tempfile
from collections import Counter

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1]
DATA = HERE / "data"
REF = HERE / "reference"
PY = sys.executable
ENV = dict(os.environ, PYTHONPATH=str(SRC), SYNTHPKG_NO_DOTENV="1",
           SYNTHPKG_ALLOW_NO_OSM="1", SYNTHPKG_STRICT_OFFLINE="1",
           PYTHONDONTWRITEBYTECODE="1", R=str(SRC))
for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "PYTHONOPTIMIZE"):
    ENV.pop(k, None)

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate_inputs(root, manifest):
    for name, expected in manifest.items():
        path = root / name
        if not path.is_file() or digest(path) != expected:
            raise SystemExit(f"Missing or different input: {path}. See README.md#reproduce-the-paper.")

def run(*args, cwd=SRC, env=ENV, capture=False):
    return subprocess.run([PY, *map(str, args)], cwd=cwd, env=env, check=True,
                          stdout=subprocess.PIPE if capture else None, text=True).stdout

def save(rows, path):
    with path.open("w", newline="") as stream:
        writer=csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

def check(out):
    suites = ["test_episodes", "test_make_domains", "test_social_routines",
              "test_timeline", "test_timeline_answers", "test_timeline_native",
              "test_venue_planning", "test_projection_isolation"]
    run("-m","pytest","-q","-p","no:cacheprovider",*[f"tests/{s}.py" for s in suites])
    run("-m","privpkg.domain_check","--out",out/"domains.json")
    run("-m","privpkg.timeline","--output",out/"timeline")
    shutil.copytree(HERE/"cases",out/"cases")
    cases=out/"cases"
    run("reproduce.py", cwd=cases/"employment")
    assert read(cases/"employment/results.json")==read(HERE/"cases/employment/results.json")
    result=json.loads(run("check.py",cwd=cases/"links",capture=True))
    assert result==read(HERE/"cases/links/results.json")
    (out/"links.json").write_text(json.dumps(result, indent=2))
    print("Both independent case fixtures match the saved results.")

def replay(out):
    counts, seen, totals = [], set(), {}
    expected=read(REF/"replay.json")
    for mode, name in (("unassisted","unassisted"),("grounded","refined")):
        row=Counter(proposed=0, compared=0, accepted=0, flags_before=0, flags_after=0)
        for i in range(1,4):
            h=f"S{i}"
            dest=out/name/h
            run("-m","privpkg.episodes",DATA/h/"dataset.nq","--output",dest,
                "--cache",DATA/"cache"/h,"--start","2026-03-01","--end","2026-03-28",
                "--refine",mode,"--seed",5200+i)
            for relative, stage in (("generated","generated"),(mode,name)):
                assert digest(dest/relative/"dataset.nq")==expected[h][stage], (h, stage, "dataset mismatch")
            edits=read(dest/"edits.json")
            row.update(proposed=len(edits["raw"]["edits"]),compared=len(edits["candidate"]),
                       accepted=len(edits["accepted"]),flags_before=len(edits["flags_before"]),
                       flags_after=len(edits["flags_after"]))
            for call in read(dest/"run.json")["calls"]:
                if call["key"] in seen:
                    assert call["stage"] in ("schedule","write")
                    continue
                seen.add(call["key"])
                group=("Plan and write" if call["stage"] in ("schedule","write")
                       else "Standard" if mode=="unassisted" else "Date cues")
                totals.setdefault(group,Counter()).update(calls=1,inputs=call["usage"]["input_tokens"],
                    outputs=call["usage"]["output_tokens"])
            print(h,mode,"matched both graph snapshots",flush=True)
        counts.append(dict(variant=name,**row))
    save(counts,out/"edits.csv")
    save([dict(stage=k,**v) for k,v in totals.items()],out/"usage.csv")
    for f in ["edits.csv","usage.csv"]:
        assert (out/f).read_text()==(REF/f).read_text(), f
    print("Edit counts and model usage match the saved pilot.")

def external(out, root):
    meta=read(HERE/"external/inputs.json")
    validate_inputs(root,meta["files"])
    for f in meta["files"]:
        shutil.copy2(root/f,out/Path(f).name)
    for f in (HERE/"external").iterdir():
        if f.is_file():shutil.copy2(f,out/f.name)
    shutil.copy2(HERE/"calendar-shapes.ttl",out/"calendar-shapes.ttl")
    for i in range(1,4):
        h=f"S{i}"
        (out/h).mkdir()
        for filename in ["observed_pkg.ttl","background_kg.ttl"]:
            shutil.copy2(DATA/h/filename,out/h/filename)
    env=dict(ENV,A=str(out),B=str(out),O=str(out),Q=str(out))
    for f in ["prepare.py","validate_shared.py","controls.py","mutation_checks.py","review.py"]:
        run(f,cwd=out,env=env)
    for f in ["shared-calendar.csv","controls.csv","mutation-checks.csv"]:
        assert (out/f).read_text()==(REF/f).read_text(), f
    print("Calendar and control results match. Ratings and record linking require independent reviewers.")

if __name__=="__main__":
    if not __debug__: raise SystemExit("Run without -O so the checks are active.")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task",choices=["check","replay","external","benchmark"])
    parser.add_argument("--data",type=Path,default=DATA,help="Directory built by prepare.py")
    parser.add_argument("--out",type=Path,help="New output directory. Default is a unique directory under runs.")
    parser.add_argument("--pcontext",type=Path,help="Local P-ContextBench checkout for the external task.")
    args=parser.parse_args()
    DATA=args.data.resolve()
    ENV["MAKE_PILOT_DATA"]=str(DATA)
    if args.task=="external" and not args.pcontext:parser.error("--pcontext is required for external")
    if args.task!="check":
        hashes=read(REF/"data.json")
        if args.task!="replay":
            hashes={k:v for k,v in hashes.items() if not k.startswith("cache/")}
        else:
            for k,v in read(REF/"replay-cache.json").items():
                if (DATA/k).is_file() and digest(DATA/k)==v:
                    hashes[k]=v
        validate_inputs(DATA,hashes)
    if args.out:
        target=args.out.resolve()
        target.mkdir(parents=True,exist_ok=False)
    else:
        directory=SRC/"runs"
        directory.mkdir(exist_ok=True)
        target=Path(tempfile.mkdtemp(prefix=args.task+"-",dir=directory))
    print("Results directory:",target,flush=True)
    if args.task=="check":check(target)
    elif args.task=="replay":replay(target)
    elif args.task=="external":external(target,args.pcontext.resolve())
    else:run(HERE/"benchmark.py",target)
    print("PASS",args.task,flush=True)
