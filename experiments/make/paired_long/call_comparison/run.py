import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["baseline", "judge", "validate"])
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--cases", type=int, nargs="+", choices=range(1, 7), default=list(range(1, 7))
    )
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    assert len(set(args.cases)) == len(args.cases)
    base = Path(os.environ["LONG_BATCH_DIR"]).resolve()
    assert base != Path(os.environ["LONG_CALL_INPUT"]).resolve()

    def case(n):
        d = base / f"long{n:02}"
        d.mkdir(exist_ok=True, parents=True)
        env = dict(
            os.environ,
            LONG_CASE=str(n),
            LONG_PILOT_OUTPUT=str(d),
            LONG_BATCH_DIR=str(base),
        )
        log = d / (args.stage + ".log")
        with log.open("w") as f:
            cmd = [
                sys.executable,
                "-u",
                "-m",
                "paired_long.call_comparison." + args.stage,
            ]
            if args.stage == "judge" and args.live:
                cmd.append("--live")
            result = subprocess.run(cmd, env=env, stdout=f, stderr=f)
        print(
            d.name,
            result.returncode,
            log.read_text()[-(800 if result.returncode else 120) :],
            flush=True,
        )
        return result.returncode

    with ThreadPoolExecutor(args.workers) as pool:
        sys.exit(int(any(list(pool.map(case, args.cases)))))


if __name__ == "__main__":
    main()
