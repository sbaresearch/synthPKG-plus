"""Run the original conditional-travel manifest in isolation after RDF export fixes."""

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "experiments/make"
LOCK = STUDY / "results/conditional-travel/freeze.json"


def replay(out, args):
    if (out / "freeze.json").read_bytes() != LOCK.read_bytes():
        raise ValueError("Supply the archived travel design, including freeze.json")
    files = json.loads(LOCK.read_text())["files"]
    archive = json.loads(gzip.decompress((STUDY / "v4-sources.json.gz").read_bytes()))
    with tempfile.TemporaryDirectory(prefix="synthpkg-travel-") as work:
        tmp = Path(work)
        # The frozen sources use the old layout; rebuild it inside the temporary tree.
        for source, folder in (
            ("privpkg", "synthpkg/privpkg"),
            ("ontology", "synthpkg/ontology"),
            ("experiments/make", "make-study"),
        ):
            shutil.copytree(
                ROOT / source,
                tmp / folder,
                ignore=shutil.ignore_patterns("__pycache__", "data", ".env")
                if folder == "make-study"
                else shutil.ignore_patterns("__pycache__", ".env"),
            )
        # Restore only files whose old contents have the exact travel-manifest digest.
        for rel, expected in files.items():
            dest = tmp / rel
            if hashlib.sha256(dest.read_bytes()).hexdigest() != expected:
                raw = archive[rel].encode()
                if hashlib.sha256(raw).hexdigest() != expected:
                    raise ValueError("Missing or altered source: " + rel)
                dest.write_bytes(raw)
        env = dict(
            os.environ,
            SYNTHPKG_NO_DOTENV="1",
            SYNTHPKG_STRICT_OFFLINE="1",
            PYTHONPATH=os.pathsep.join(
                str(tmp / p) for p in ("synthpkg", "make-study")
            ),
        )
        subprocess.run(
            [
                sys.executable,
                "make-study/conditional_travel.py",
                str(out.resolve()),
                *args,
            ],
            env=env,
            cwd=tmp,
            check=True,
        )


if __name__ == "__main__":
    replay(Path(sys.argv[1]), sys.argv[2:])
