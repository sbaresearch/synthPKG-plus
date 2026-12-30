"""Reproduce the reported assessments from archived responses without network access."""
import argparse
import csv
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RELEASE = HERE.parent
REPO = RELEASE.parents[3]
RATES = {"gpt-5.4-mini-2026-03-17": (0.75, 4.50), "claude-opus-5-6": (4, 20),
         "gpt-6.3-astra": (8, 40)}
CATEGORIES = {"life_story", "recurrence", "planning", "correspondence"}
OPTIONS = ("after", "before", "equal", "uncertain", "disagreement")


def require(ok, text):
    if not ok:
        raise ValueError(text)


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))


def export(path, data):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def unpack(name, dest):
    for line in (RELEASE / "SHA256SUMS.txt").read_text().splitlines():
        if line.endswith("  " + name):
            require(hashlib.sha256((RELEASE/name).read_bytes()).hexdigest() == line.split()[0],
                    "Archive checksum mismatch: " + name)
            break
    else:
        raise ValueError("Missing archive checksum: " + name)
    with zipfile.ZipFile(RELEASE / name) as z:
        z.extractall(dest)


def replay(src, run, responses, restricted):
    dest = run/"provider/responses"
    dest.mkdir(parents=True)
    for path in responses.glob("*.json"):
        shutil.copyfile(path, dest / path.name)
    cmd = [sys.executable, "-m", "paired_long.pipeline.reassess",
           "--source", str(src), "--out", str(run)]
    if restricted:
        cmd.append("--unchanged-orders-only")
    env = dict(os.environ, SYNTHPKG_NO_DOTENV="1", SYNTHPKG_ALLOW_NO_OSM="1",
               PYTHONPATH=os.pathsep.join(str(REPO/d) for d in (".", "experiments/make")))
    subprocess.run(cmd, check=True, cwd=REPO, env=env, stdout=subprocess.DEVNULL)
    require(read(run/"outcomes.json")["calls"] == 0, "Offline replay expected")
    data = rows(run/"comparison.csv")
    cases = {(e["person"], e["mode"], e["key"]): e for e in data}
    require(len(cases) == len(data) == 113, "Incomplete assessment")
    return cases


def costs(src, primary, sensitivity, dest):
    tasks = defaultdict(list)
    for file in sorted(src.glob("long??/calls/*/*/answer.json")):
        stage = file.parent.parent.name
        if stage == "history_preference":
            continue  # the 24 obsolete batches were replaced by independent requests
        key = json.loads((file.parent/"requests.jsonl").read_text().splitlines()[-1])["key"]
        data = read(file.parents[3]/"provider/responses"/(key+".json"))
        require(data["answer"] == read(file), "Cached answer mismatch")
        group = "generation" if stage in CATEGORIES else (
            "assessment" if stage.startswith("blind_") else "refinement")
        tasks[group, stage, data["model"]].append(data)
    seen = set()
    for folder, group in [(primary, "assessment"), (sensitivity, "sensitivity_only")]:
        for f in sorted(folder.glob("calls/**/requests/*.json")):
            if f.stem in seen:
                continue
            seen.add(f.stem)
            data = read(folder/"provider/responses"/f.name)
            require(data["key"] == f.stem and data["answer"]["q0"] == read(f.parents[1]/"answer.json"),
                    "Response mismatch")
            tasks[group, "individual_preference", data["model"]].append(data)
    require(len(seen) == 249, "Unexpected number of distinct requests")
    result = []
    summary = defaultdict(Counter)
    for (group, stage, model), data in sorted(tasks.items()):
        usages = [r["usage"] for r in data]
        n = sum(u["input_tokens"] + u.get("cache_read_input_tokens", 0) +
                u.get("cache_creation_input_tokens", 0) for u in usages)
        t = sum(u["output_tokens"] for u in usages)
        a, b = RATES[model]
        durations = [r["seconds"] for r in data]
        values = dict(calls=len(data), input=n, output=t, usd=(a*n+b*t)/1e6,
                      summed_seconds=sum(durations))
        result.append(dict(group=group, stage=stage, model=model, **values,
                           median_seconds=statistics.median(durations)))
        summary[group].update(values)
        if group != "sensitivity_only":
            summary["primary"].update(values)
    export(dest/"run-cost.csv", result)
    return {k: {field: round(v, 8) for field, v in d.items()} for k, d in summary.items()}


def report(archive, primary, sensitivity, dest, usage):
    results = archive/"results"
    by_hist = defaultdict(Counter)
    actions = defaultdict(Counter)
    controls, comparisons = [], []
    for key, x in primary.items():
        y = sensitivity[key]
        require(x["action"] in ("control", "retailer") or x == y, "Unexpected difference")
        if x["action"] == "control":
            controls.append(dict(person=key[0], mode=key[1], key=key[2],
                                 preference=x["revised_judgment"]))
        else:
            by_hist[key[:2]][x["revised_judgment"]] += 1
        comparisons.append(dict(**x, restricted_judgment=y["revised_judgment"],
                                restricted_context=y["context"] if y["context"] != x["context"] else "",
                                restricted_votes=y["new_votes"] if y["context"] != x["context"] else ""))
    edits = rows(results/"edits.csv")
    for x in edits:
        if x["applied"] == "True":
            entry = primary[x["person"], x["mode"], x["seq"]]
            require((x["preference"], x["action"]) == (entry["original_judgment"], entry["action"]),
                    "Mismatch with archived decision")
            x.update(preference=entry["revised_judgment"], votes=entry["new_votes"])
        actions[x["action"]][x["preference"]] += 1
    histories = rows(results/"history.csv")
    for x in histories:
        counts = by_hist[x["person"], x["mode"]]
        require(sum(counts.values()) == int(x["broader_applied"]), "Unmatched edits")
        for vote in OPTIONS:
            x["preferred_" + vote] = counts[vote]
    require(len(controls) == 24 and len(histories) == len(by_hist) == 12, "Unexpected cohort")
    for name, data in [("history", histories), ("edits", edits), ("controls", controls),
                       ("assessment/comparisons", comparisons)]:
        export(dest/(name + ".csv"), data)
    summary = read(results/"summary.json")
    for field in ("new_provider_calls", "incremental_usd"):
        summary.pop(field, None)
    for vote in OPTIONS:
        summary["preferred_" + vote] = sum(x["preferred_" + vote] for x in histories)
    summary.update(decisions_by_action=actions, identical_controls=Counter(x["preference"] for x in controls),
                   model_usage=usage, assessment="one comparison per request with earlier orders")
    (dest/"summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(usage, indent=2))
    print("Everyday activities and purchases", sum(by_hist.values(), Counter()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New directory for rebuilt tables")
    dest = parser.parse_args().out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    (dest/"assessment").mkdir()
    with tempfile.TemporaryDirectory() as temp:
        t = Path(temp)
        unpack("PKG-6x4-reproduction.zip", t)
        unpack("assessment/responses.zip", t/"responses")
        src = t/"runs/pkg6-coordinated"
        for x in rows(t/"results/graphs.csv"):
            graph = src/x["person"]/x["mode"]/x["person"]/(x["stage"] + ".nq")
            require(hashlib.sha256(graph.read_bytes()).hexdigest() == x["sha256"], "Graph changed")
        primary = replay(src, t/"primary", t/"responses", False)
        restricted = replay(src, t/"restricted", t/"responses", True)
        usage = costs(src, t/"primary", t/"restricted", dest)
        report(t, primary, restricted, dest, usage)
    differences = []
    for name in ("history.csv", "edits.csv", "controls.csv", "assessment/comparisons.csv",
                 "summary.json", "run-cost.csv"):
        if (RELEASE/name).read_bytes() != (dest/name).read_bytes():
            differences.append(name)
    require(not differences, "Different from published files: " + ", ".join(differences))
    print("All six tables match the release.")


if __name__ == "__main__":
    main()
