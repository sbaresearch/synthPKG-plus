"""Replay both refiners and both judgments from the two offline evidence packages."""

import argparse
import gzip
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import replay_behavioural
from behavioural_pilot import digest, read

HERE = Path(__file__).resolve().parent
REF = HERE / "results" / "behavioural-cross"


def replay(root):
    root = root.resolve()
    root.mkdir(exist_ok=False, parents=True)
    prior = root / "previous"
    replay_behavioural.replay(prior)
    cache = root / "cross" / "responses"
    cache.mkdir(parents=True)
    data = json.loads(gzip.decompress((REF / "responses.json.gz").read_bytes()))
    for key, value in data.items():
        if not re.fullmatch(r"[a-f0-9]{64}", key) or value["key"] != key:
            raise ValueError("Invalid cached request ID")
        (cache / (key + ".json")).write_text(json.dumps(value))
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")
    }
    env.update(SYNTHPKG_NO_DOTENV="1", SYNTHPKG_ALLOW_NO_OSM="1")
    subprocess.run(
        [
            sys.executable,
            str(HERE / "behavioural_cross.py"),
            str(prior / "source"),
            str(prior / "choices"),
            str(root / "cross"),
        ],
        check=True,
        env=env,
    )
    checks = read(REF / "checksums.json")
    for name, value in checks.items():
        p = (root / "cross" / name).resolve()
        if not p.is_relative_to(root / "cross") or digest(p) != value:
            raise ValueError("File mismatch: " + name)
    print("Verified", len(checks), "cross-model files against the frozen results.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    replay(parser.parse_args().out)
