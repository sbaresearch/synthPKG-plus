"""Cache complete critique inputs and decisions separately from changes to the RDF dataset."""

import gc
import sys
import time

from paired_long.base import ID, ROOT, client, read, save
from paired_long.expanded.prepare import sha
from paired_long.full.evidence import load
from paired_long.pipeline.review import evidence, proposals


def propose(arm, c):
    p = ROOT / arm / ID
    data = p / "intermediate.nq"
    if "--wait" in sys.argv:
        for _ in range(1500):
            if (p / "initial-audit.json").exists():
                break
            time.sleep(1)
    source = sha(data)
    assert read(p / "intermediate-audit.json")["sha256"] == source
    env = read(ROOT / ("planning-context.json" if arm == "LLM" else "environment.json"))
    ds = load(data)
    view, _ = evidence(ds, env)
    del ds
    gc.collect()
    save(p / "review-input.json", view)
    review, choice = proposals(c, arm, view)
    save(p / "review-output.json", dict(sha256=source, review=review, proposal=choice))
    print(
        ID,
        arm,
        len(review["issues"]),
        "observations",
        len(choice["edits"]),
        "proposals",
        flush=True,
    )


if __name__ == "__main__":
    c = client("--live" in sys.argv)
    for arm in ["Rule", "LLM"]:
        propose(arm, c)
