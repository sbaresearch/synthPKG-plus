"""Offline replay of the small development study. Rechecks saved input fingerprints,
model request keys, RDF, stage decisions and blinded evaluations. No live mode.
"""

import argparse
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

from behavioural_pilot import HISTORIES, INPUTS, digest, read

HERE = Path(__file__).resolve().parent
REF = HERE / "results" / "behavioural-pilot"
LABELS = ["open", "choices"]


def replay(root):
    root = root.resolve()
    root.mkdir(exist_ok=False, parents=True)
    records = json.loads(gzip.decompress((REF / "evidence.json.gz").read_bytes()))
    for name, value in records.items():
        dest = (root / name).resolve()
        source = name in {
            f"source/{case}/{file}" for case in HISTORIES for file in INPUTS
        }
        if (
            not dest.is_relative_to(root)
            or dest.suffix != ".json"
            or not (source or dest.parent.parent.name == "responses")
        ):
            raise ValueError("Unexpected replay path")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(value)
    env = dict(os.environ, SYNTHPKG_NO_DOTENV="1", SYNTHPKG_ALLOW_NO_OSM="1")
    env.pop("OPENAI_API_KEY", None)

    def run(script, label, *args):
        subprocess.run(
            [
                sys.executable,
                str(HERE / script),
                str(root / "source"),
                str(root / label),
                *args,
            ],
            check=True,
            env=env,
        )

    for label in LABELS:
        run(
            "behavioural_pilot.py",
            label,
            *(["--choices"] if label == "choices" else []),
        )
    run("behavioural_focus.py", "choices")
    checks = read(REF / "checksums.json")
    for f, expected in checks.items():
        if digest(root / f) != expected:
            raise ValueError("Replay differs: " + f)
    print(
        "Verified",
        len(checks),
        "files, including all six pairs of baseline and behavioural scores in both runs.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    replay(parser.parse_args().out)
