"""Run from the root of the generator repository. The default is offline replay."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from journal.common import read
from longitudinal_design import load_config

STEPS = [
    "input",
    "native",
    "story",
    "prepare",
    "plan",
    "render",
    "communication",
    "behaviour",
    "export",
    "evaluation",
    "assess",
    "propose",
    "refine",
    "judge",
]


def module(step):
    if step in ("propose", "refine", "judge"):
        return "paired_long.pipeline." + step
    if step in ("story", "prepare", "render", "export"):
        return "paired_long.full." + step
    if step in ("communication", "behaviour", "assess", "evaluation"):
        return "paired_long.expanded." + step
    return "paired_long." + ("base" if step == "input" else step)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--config", type=Path, default=Path("experiments/make/config/longitudinal.yaml")
    )
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--cache",
        type=Path,
        help="Only responses with identical request hashes are reusable",
    )
    ap.add_argument("--cases", nargs="+", type=int)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--limit", type=float, default=6)
    ap.add_argument("--start", choices=STEPS, default=STEPS[0])
    ap.add_argument("--stop", choices=STEPS, default=STEPS[-1])
    args = ap.parse_args()
    cfg = load_config(args.config)
    cases = args.cases or list(range(1, len(cfg["profiles"]) + 1))
    if (
        args.workers < 1
        or len(cases) != len(set(cases))
        or any(not 1 <= i <= len(cfg["profiles"]) for i in cases)
    ):
        ap.error("Invalid cases or worker count")
    if not 0 < args.limit <= 12 or STEPS.index(args.stop) < STEPS.index(args.start):
        ap.error("Invalid cost or stage range")
    root = args.out.resolve()
    if args.cache and root == args.cache.resolve():
        ap.error("Use a new output directory")
    root.mkdir(exist_ok=True, parents=True)
    signature = hashlib.sha256(args.config.read_bytes()).hexdigest()
    marker = root / "config.yaml"
    if marker.exists() and marker.read_bytes() != args.config.read_bytes():
        ap.error("Changed configuration requires a new output directory.")
    if not marker.exists():
        shutil.copyfile(args.config, marker)

    def one(num):
        ident = f"long{num:02}"
        d = root / ident
        d.mkdir(exist_ok=True)
        env = dict(
            os.environ,
            LONG_BATCH_DIR=str(root),
            LONG_PILOT_OUTPUT=str(d),
            LONG_CASE=str(num),
            LONG_REFERENCE=str(root),
            PKG_SCENARIOS=str(args.config.resolve()),
            PKG_STUDY_LIMIT=str(args.limit),
            SYNTHPKG_NO_DOTENV="1",
            SYNTHPKG_ALLOW_NO_OSM="1",
        )
        if args.cache:
            target = d / "provider/responses"
            target.mkdir(parents=True, exist_ok=True)
            for f in (args.cache / ident / "provider/responses").glob("*.json"):
                if not (target / f.name).exists():
                    shutil.copyfile(f, target / f.name)
        for step in STEPS[STEPS.index(args.start) : STEPS.index(args.stop) + 1]:
            if (
                step != "input"
                and read(d / "environment.json")["config_hash"] != signature
            ):
                raise RuntimeError("Environment/config mismatch")
            path = d / (step + ".log")
            cmd = [sys.executable, "-u", "-m", module(step)]
            if step == "native":
                cmd = ["bash", "experiments/make/paired_long/native.sh", str(num)]
            if args.live and step in [
                "story",
                "plan",
                "communication",
                "behaviour",
                "evaluation",
                "assess",
                "propose",
                "refine",
                "judge",
            ]:
                cmd += ["--live"]
            t = time.monotonic()
            with path.open("w") as f:
                res = subprocess.run(cmd, env=env, stdout=f, stderr=f)
            with (d / "pipeline.jsonl").open("a") as f:
                f.write(
                    json.dumps(
                        dict(
                            stage=step,
                            elapsed_s=time.monotonic() - t,
                            status=res.returncode,
                        )
                    )
                    + "\n"
                )
            print(
                ident,
                step,
                res.returncode,
                path.read_text()[-(850 if res.returncode else 85) :],
                flush=True,
            )
            if res.returncode:
                return res.returncode
        return 0

    with ThreadPoolExecutor(args.workers) as pool:
        if any(list(pool.map(one, cases))):
            sys.exit(1)
    if args.stop == "judge":
        from paired_long.pipeline.report import report

        report(root, cases)


if __name__ == "__main__":
    main()
