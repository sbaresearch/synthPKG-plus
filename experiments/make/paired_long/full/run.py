"""Launch isolated, metered runs. No network access unless explicitly enabled."""

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "stage",
        choices=[
            "story",
            "reuse",
            "prepare",
            "plan",
            "render",
            "communication",
            "behaviour",
            "export",
            "evaluation",
            "assess",
            "domain",
            "apply",
            "judge",
        ],
    )
    p.add_argument("--live", action="store_true")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--cases", nargs="+", type=int, default=list(range(1, 7)))
    args = p.parse_args()
    assert len(set(args.cases)) == len(args.cases) and all(
        1 <= n <= 6 for n in args.cases
    )

    def one(num):
        root = Path(os.environ["LONG_BATCH_DIR"]) / f"long{num:02}"
        root.mkdir(exist_ok=True, parents=True)
        env = dict(
            os.environ,
            LONG_PILOT_OUTPUT=str(root),
            LONG_CASE=str(num),
            LONG_REFERENCE=str(root.parent),
        )
        mod = (
            "paired_long."
            if args.stage == "plan"
            else "paired_long.expanded."
            if args.stage in ["communication", "behaviour", "evaluation", "assess"]
            else "paired_long.full."
        ) + args.stage
        print("start", num, args.stage, flush=True)
        cmd = [sys.executable, "-u", "-m", mod] + (["--live"] if args.live else [])
        f = root / ("full-" + args.stage + ".log")
        with f.open("a") as out:
            rc = subprocess.run(cmd, env=env, stdout=out, stderr=out).returncode
        print(num, rc, f.read_text()[-(1350 if rc else 160) :], flush=True)
        return rc

    with ThreadPoolExecutor(args.workers) as pool:
        sys.exit(int(any(list(pool.map(one, args.cases)))))


if __name__ == "__main__":
    main()
