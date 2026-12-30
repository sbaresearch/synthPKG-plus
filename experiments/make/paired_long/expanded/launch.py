"""Run one stage in isolated case processes with a shared budget."""

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument(
    "stage",
    choices=["communication", "behaviour", "evaluation", "export", "assess", "paired"],
)
p.add_argument("--cases", nargs="+", type=int, required=True)
p.add_argument("--workers", type=int, default=2)
p.add_argument("--live", action="store_true")
args = p.parse_args()


def run(i):
    key = f"long{i:02}"
    root = Path(os.environ["LONG_BATCH_DIR"]) / key
    assert root.name == key and (root / "baseline.json").exists()
    env = dict(os.environ, LONG_CASE=str(i), LONG_PILOT_OUTPUT=str(root))
    cmd = [sys.executable, "-u", "-m", "paired_long.expanded." + args.stage]
    if args.live:
        cmd += ["--live"]
    print("start", key, args.stage, flush=True)
    file = root / (args.stage + ".log")
    with file.open("a") as f:
        r = subprocess.run(cmd, env=env, stdout=f, stderr=f)
    if r.returncode:
        print(key, file.read_text()[-700:], flush=True)
    else:
        print(key, file.read_text()[-240:], flush=True)
    return r.returncode


if len(set(args.cases)) != len(args.cases):
    raise ValueError("duplicate")
with ThreadPoolExecutor(max_workers=args.workers) as pool:
    sys.exit(int(any(list(pool.map(run, args.cases)))))
