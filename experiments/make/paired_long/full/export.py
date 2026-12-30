"""Evaluate the first two refiners independently before broader activity review."""

import gc

from paired_long.base import ID, ROOT, read, save
from paired_long.expanded.export import put, validate
from paired_long.expanded.prepare import sha
from paired_long.measure import extract_changes


def run(arm):
    p = ROOT / arm / ID
    e = read(ROOT / "environment.json")
    v = read(p / "view.json")
    design = read(p / "design.json")
    assert (
        e["seed"] == design["seed"]
        and design["changes"] == read(ROOT / "Rule" / ID / "design.json")["changes"]
    )
    for version in design["variants"]:
        assert sha(p / (version + ".nq")) == design["variants"][version]["sha256"]
    put(p, v, e)
    gc.collect()
    results = {}
    for version in ["before", "after"]:
        results[version] = validate(p, v, e, version)
        gc.collect()
    extract_changes(p, e, v)
    save(p / "initial-audit.json", results)
    (p / "after.nq").replace(p / "intermediate.nq")
    (p / "after-audit.json").replace(p / "intermediate-audit.json")


if __name__ == "__main__":
    for arm in ["Rule", "LLM"]:
        run(arm)
