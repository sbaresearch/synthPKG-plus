"""Orchestrate the separately stored cases. No API requests without --live."""

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parents[3]
ROOT = Path(os.environ.get("LONG_BATCH_DIR", BASE / "runs/long-paired-v2"))
STAGES = ["input", "native", "plan", "render", "review", "finish", "assess", "daily"]


def run(i, stages, live=False):
    key = f"long{i:02}"
    root = ROOT / key
    root.mkdir(exist_ok=True, parents=True)
    env = dict(
        os.environ,
        LONG_BATCH_DIR=str(ROOT),
        LONG_PILOT_OUTPUT=str(root),
        LONG_CASE=str(i),
    )
    env.update(
        PYTHONPATH=str(BASE) + os.pathsep + str(BASE / "experiments/make"),
        SYNTHPKG_NO_DOTENV="1",
        SYNTHPKG_ALLOW_NO_OSM="1",
    )
    for stage in stages:
        t = time.monotonic()
        print(key, stage, "started", flush=True)
        cmd = [
            sys.executable,
            "-u",
            "-m",
            "paired_long." + ("base" if stage == "input" else stage),
        ]
        if stage in ["native", "render"]:
            cmd = ["bash", f"experiments/make/paired_long/{stage}.sh", str(i)]
        if stage in ["finish", "daily"]:
            cmd += ["Rule", "LLM"]
        if stage in ["plan", "review", "assess"] and live:
            cmd += ["--live"]
        log = root / (stage + ".log")
        with log.open("a") as f:
            start = datetime.now(timezone.utc).isoformat()
            result = subprocess.run(
                cmd, cwd=BASE, env=env, stdout=f, stderr=subprocess.STDOUT
            )
        elapsed = round(time.monotonic() - t, 3)
        with (root / "timing.jsonl").open("a") as f:
            f.write(
                json.dumps(
                    dict(
                        stage=stage,
                        start=start,
                        wall_s=elapsed,
                        returncode=result.returncode,
                    )
                )
                + "\n"
            )
        if result.returncode:
            print(key, stage, "failed", log.read_text()[-800:], flush=True)
            return False
        print(key, stage, elapsed, "s", flush=True)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases", nargs="+", type=int, required=True, choices=range(1, 7)
    )
    parser.add_argument("--stages", nargs="+", choices=STAGES, default=STAGES)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if len(set(args.cases)) != len(args.cases):
        raise ValueError("duplicate case")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda i: run(i, args.stages, args.live), args.cases))
    if not all(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
