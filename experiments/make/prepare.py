"""Rebuild release inputs in an empty folder using only local, fictional data."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import benchmark

ROOT = Path(__file__).resolve().parent
REF = ROOT / "reference"


def rebuild(dest):
    if dest.exists():
        raise FileExistsError("Keep existing inputs intact. Select a fresh --out.")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        stage = Path(temp)
        for spec in json.loads((ROOT / "external/manifest.json").read_text()):
            name = "S" + str(spec["id"])
            print("Generating", name, flush=True)
            benchmark.generate(
                output_dir=stage / name,
                personas=[benchmark.setup(spec)],
                sensor_days=365,
                seed=spec["S_seed"],
                use_llm_narrative=False,
                use_llm_realism=False,
                refine_iters=0,
                strict_offline=True,
                workers=1,
            )
        for source in (REF / "cache").glob("*/*.json"):
            item = json.loads(source.read_text())
            item["request_sha256"] = source.stem.split("-")[-1]
            path = stage / source.relative_to(REF)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(item, indent=2, sort_keys=True, ensure_ascii=False)
            )
        files = json.loads((REF / "data.json").read_text())
        files.update(json.loads((REF / "replay-cache.json").read_text()))
        for rel, expected in files.items():
            if hashlib.sha256((stage / rel).read_bytes()).hexdigest() != expected:
                raise ValueError("Replay input mismatch: " + rel)
        shutil.copytree(stage, dest)
    print("PASS prepared all inputs at", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "data")
    rebuild(parser.parse_args().out.resolve())
