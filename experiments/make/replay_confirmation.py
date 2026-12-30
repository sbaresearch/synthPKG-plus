"""Verify the frozen confirmation without a network connection or API credentials."""

import argparse
import gzip
import json
import shutil
from pathlib import Path

import confirmation
import confirmation_report
import confirmation_stress
from journal.common import read, save

REF = Path(__file__).resolve().parent / "results" / "confirmation12"
INPUTS = [
    "freeze.json",
    "freeze.sha256",
    "inputs.json",
    "confirmation/protocol.json",
    "confirmation/design.json",
    "confirmation/engine.json",
    "stress/march_01/stress-input.json",
]


def archive(base):
    confirmation.verify(base)
    cache = {}
    for f in base.glob("**/responses/*/*.json"):
        obj = read(f)
        assert f.stem == obj["key"] and set(obj) <= {
            "response",
            "usage",
            "key",
            "model",
            "seconds",
        }
        cache[str(f.relative_to(base))] = obj
    print(len(cache), "responses")
    REF.mkdir(parents=True, exist_ok=True)
    (REF / "responses.json.gz").write_bytes(
        gzip.compress(
            json.dumps(cache, sort_keys=True, ensure_ascii=False).encode(), mtime=0
        )
    )
    for k in INPUTS + ["cost.json", "stress/march_01/matches.json"]:
        (REF / k).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(base / k, REF / k)
    for k in ("scores", "report"):
        shutil.copytree(base / k, REF / k, dirs_exist_ok=True)


def replay(base):
    if Path(__file__).with_name("v4-sources.json.gz").is_file():
        from frozen_v4 import run

        return run(base)
    base.mkdir(exist_ok=False, parents=True)
    for name in INPUTS:
        (base / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(REF / name, base / name)
    confirmation.verify(base)
    for name, obj in json.loads(
        gzip.decompress((REF / "responses.json.gz").read_bytes())
    ).items():
        target = (base / name).resolve()
        if not (
            target.is_relative_to(base.resolve())
            and target.suffix == ".json"
            and target.stem == obj["key"]
            and target.parent.parent.name == "responses"
        ):
            raise ValueError("Invalid cache path")
        save(target, obj)
    confirmation.run(base, live=False, workers=1)
    confirmation_stress.run(base, live=False)
    confirmation_report.report(base, base / "report")
    for folder in ("scores", "report"):
        for f in sorted((REF / folder).glob("*")):
            if f.read_bytes() != (base / folder / f.name).read_bytes():
                raise ValueError("Mismatch " + f.name)
            print("Verified", f.name)
    assert read(REF / "stress/march_01/matches.json") == read(
        base / "stress/march_01/matches.json"
    )
    print("All frozen outputs reproduced. No API calls.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("--archive", action="store_true")
    args = p.parse_args()
    (archive if args.archive else replay)(args.base)
