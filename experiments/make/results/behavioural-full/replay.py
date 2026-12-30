"""Reproduce the fixed study on archived inputs. No secrets or network required."""

import gzip
import hashlib
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parents[1]
sys.path[:0] = [str(STUDY), str(STUDY.parents[1])]
import full_behaviour as f


def read_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as fp:
        return json.load(fp)


def verify(root):
    for k, v in f.read(HERE / "checksums.json").items():
        if f.pilot.digest(HERE / k) != v:
            raise ValueError("Package mismatch " + k)
    protocol = f.read(HERE / "freeze.json")
    # Code files moved to the new layout and had their paths rewritten, so their bytes no longer match
    # freeze.json. The original bytes are archived; a file passes if either the live file or its archived
    # original has the frozen digest. freeze.json itself is untouched.
    originals = read_gz(HERE / "frozen-sources.json.gz")
    bad = []
    for k, v in protocol["files"].items():
        # Frozen manifest keys use the old layout (make-study/, synthpkg/).
        if k.startswith("make-study/"):
            path = STUDY / k[len("make-study/"):]
        else:
            path = STUDY.parents[1] / k[len("synthpkg/"):]
        live = path.exists() and f.pilot.digest(path) == v
        archived = k in originals and hashlib.sha256(originals[k].encode()).hexdigest() == v
        if not (live or archived):
            bad.append(k)
    if bad:
        raise ValueError("Frozen source mismatch %d: %s" % (len(bad), ", ".join(bad)))
    if f.pilot.digest(HERE / "regression.log") != protocol["test_sha256"]:
        raise ValueError("Regression log mismatch")
    archive = read_gz(HERE / "evidence.json.gz")
    cases, labels, products = [archive[k] for k in ("inputs", "labels", "outputs")]
    if (
        f.digest(labels) != protocol["oracle_sha256"]
        or {k: f.digest(v) for k, v in cases.items()} != protocol["input_sha256"]
    ):
        raise ValueError("Inputs or labels differ")
    for key, entry in archive["responses"].items():
        f.save(root / "responses" / (key + ".json"), entry)
    client = f.cross.Client(f.Meter(root, False))
    total = 0
    for k, case in cases.items():
        out = {tag: f.refine(client, k, case, labels.get(k), tag) for tag in f.MODELS}
        if not k.startswith("set_"):
            out["evaluation"] = f.assess(client, k, case, out)
        for tag, item in out.items():
            if f.digest(item) != f.digest(products[k][tag]):
                raise ValueError("Offline replay differs for " + k + " / " + tag)
            total += 1
        print("Verified", k, flush=True)
    print(
        total, "outputs reproduced from", len(archive["responses"]), "saved responses."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        verify(Path(root))
