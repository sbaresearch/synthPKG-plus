"""Compare replayed PKG-6x4 graphs with the stored run: byte-identical, except the long01-LLM configHash line.

Usage: check_replay_graphs.py <unpacked PKG-6x4-reproduction root>
Expected: byte-identical, except the 6 long01-LLM graphs. Their only difference is the generation-activity
configHash literal: it hashes the per-phase planned trips, and the trip distance in accepted-story.json differs
in its last floating-point digit (958.3286107132645 here, ...643 in the stored run: platform libm/trig rounding).
Nothing else differs. The check below accepts exactly that and nothing more.
"""
import json, re, sys
from pathlib import Path
src = Path(sys.argv[1]); new_root, old_root = src / "runs/replay", src / "runs/pkg6-coordinated"
HASH_LINE = re.compile(rb'^<[^ >]*/long01_generation_activity> <[^ >]*/synthpkg/configHash> "[0-9a-f]{16}"\^\^<[^ >]*#string> <[^ >]*/benchmark_annotations> \.$')
same = hash_only = total = 0
for new in sorted(new_root.glob("long0*/*/long0*/*.nq")):
    old = old_root / new.relative_to(new_root); total += 1
    if new.read_bytes() == old.read_bytes():
        same += 1; continue
    a, b = set(new.read_bytes().splitlines()), set(old.read_bytes().splitlines())
    diff = a ^ b
    rel = new.relative_to(new_root).parts
    assert rel[:2] == ("long01", "LLM"), f"unexpected difference in {new}"
    assert len(a - b) == len(b - a) == 1 and all(HASH_LINE.match(x) for x in diff), f"more than the configHash differs in {new}"
    hash_only += 1
def close(x, y):  # same structure; floats equal to 1e-12 relative, everything else exact
    if isinstance(x, float) and isinstance(y, float):
        return abs(x - y) <= 1e-12 * max(abs(x), abs(y))
    if isinstance(x, dict) and isinstance(y, dict):
        return x.keys() == y.keys() and all(close(x[k], y[k]) for k in x)
    if isinstance(x, list) and isinstance(y, list):
        return len(x) == len(y) and all(close(i, j) for i, j in zip(x, y))
    return x == y
for name in ("accepted-story.json",):
    n, o = (json.loads((r / "long01" / name).read_text()) for r in (new_root, old_root))
    assert close(n, o), f"{name}: differs by more than float rounding"
print(f"replayed graphs: {same}/{total} byte-identical to the stored run, {hash_only} (long01 LLM) differ only in the configHash line; "
      "long01 accepted-story.json differs only by float rounding")
sys.exit(0 if same + hash_only == total and total else 1)
