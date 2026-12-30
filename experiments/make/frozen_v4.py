"""Materialise and verify the exact pre-v5 sources in isolation for offline replay."""

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = "f4c212bd9ce0469c7268c94be7d44343713eeffe22e25029a0e375935d41a95d"


def run(base, *, verify_only=False):
    if not __debug__:
        raise RuntimeError(
            "The frozen verification uses assertions. Do not run with -O."
        )
    lock = (ROOT / "make-study/results/confirmation12/freeze.json").read_bytes()
    if hashlib.sha256(lock).hexdigest() != PIN:
        raise ValueError("Unexpected frozen manifest")
    manifest = json.loads(lock)["files"]
    archived = json.loads(
        gzip.decompress(Path(__file__).with_name("v4-sources.json.gz").read_bytes())
    )
    if not archived.keys() <= manifest.keys():
        raise ValueError("Unrecognised archived source")
    with tempfile.TemporaryDirectory(prefix="synthpkg-v4-") as target:
        temp = Path(target)
        for directory in ("make-study", "synthpkg/privpkg", "synthpkg/ontology"):
            shutil.copytree(
                ROOT / directory,
                temp / directory,
                ignore=shutil.ignore_patterns(
                    "__pycache__",
                    ".pytest_cache",
                    ".ruff_cache",
                    "v4-sources.json.gz",
                    ".env",
                ),
            )
        for rel, text in archived.items():
            (temp / rel).write_bytes(text.encode())
        # The original manifest covered Python and configuration, but not SHACL.
        # Reproduce historical numbers with the original shapes before re-export.
        original = ROOT / "make-study/results/confirmation12/shapes-original.ttl"
        if hashlib.sha256(original.read_bytes()).hexdigest() != (
            "6c87348e7a594994a36c61d61fad98725021f87a94a1ec8be3dfc6347fe0ff44"
        ):
            raise ValueError("Unexpected original shapes")
        shutil.copyfile(original, temp / "synthpkg/ontology/shapes.ttl")
        for rel, expected in manifest.items():
            if hashlib.sha256((temp / rel).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Frozen source mismatch in {rel}")
        runner = "confirmation.py" if verify_only else "replay_confirmation.py"
        command = [
            sys.executable,
            str(temp / "make-study" / runner),
            str(base.resolve()),
        ]
        if verify_only:
            command.append("--verify")
        env = dict(
            os.environ,
            PYTHONPATH=os.pathsep.join(
                str(temp / q) for q in ["synthpkg", "make-study"]
            ),
            SYNTHPKG_NO_DOTENV="1",
            SYNTHPKG_STRICT_OFFLINE="1",
            SYNTHPKG_ALLOW_NO_OSM="1",
        )
        for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "PYTHONOPTIMIZE"):
            env.pop(key, None)
        subprocess.run(command, cwd=temp, env=env, check=True)
        print("Verified archived v4 sources and inputs against", PIN)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    run(args.base, verify_only=args.verify)
