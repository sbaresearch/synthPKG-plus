#!/usr/bin/env python3
"""Generate scripts/reproduce/expected/<script>.json from docs/paper-claims.json.

Checked claims: status mapped, suspect, pass or fail (pass/fail = already reproduced), or unmapped with reproduce_class a|b
(suspect claims of class c are excluded). Timing claims are reported only;
out_of_scope, withheld and class c claims are excluded. Both lists go to _not_checked.json.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_OF = {
    "E1": "competency_questions", "E5": "competency_questions", "E7": "competency_questions",
    "E2": "daily_life_changes", "E3": "refinement", "E6": "ontology", "E8": "controlled",
    "E9": "calendar_comparison", "E10": "scheduling", "E11": "travel", "E4": "costs",
}
# E1-037 is the same v1.0 compatibility test as E6-046; ontology.sh computes it.
SCRIPT_OVERRIDE = {"E1-037": "ontology"}


def classify(claim):
    """Return (script, None) for a checked claim or (None, reason) for an excluded one."""
    status, cls = claim["status"], claim.get("reproduce_class")
    if status == "timing":
        return None, "timing (reported only)"
    if status in ("out_of_scope", "withheld"):
        return None, status
    if cls == "c":
        return None, "class c"
    if status in ("mapped", "suspect", "pass", "fail") or (status == "unmapped" and cls in ("a", "b")):
        exp = claim["experiment"]
        if exp not in SCRIPT_OF:
            raise ValueError(f"claim {claim['id']}: no script for experiment {exp}")
        return SCRIPT_OVERRIDE.get(claim["id"], SCRIPT_OF[exp]), None
    raise ValueError(f"claim {claim['id']}: unhandled status {status!r} class {cls!r}")


def generate(claims_path, out_dir):
    """Write expected files (skipped when out_dir is None); return {script: claim count}."""
    claims = json.loads(Path(claims_path).read_text())
    expected, excluded = {}, []
    for c in claims:
        script, reason = classify(c)
        if script:
            expected.setdefault(script, {})[c["id"]] = {
                "value": c["value"], "precision": c["precision"], "text": c["text"]}
        else:
            excluded.append({"id": c["id"], "reason": reason})
    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for script, body in expected.items():
            (out_dir / f"{script}.json").write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n")
        (out_dir / "_not_checked.json").write_text(json.dumps(excluded, indent=1) + "\n")
    return {s: len(b) for s, b in expected.items()}


if __name__ == "__main__":
    counts = generate(ROOT / "docs" / "paper-claims.json", ROOT / "scripts" / "reproduce" / "expected")
    for script, n in sorted(counts.items()):
        print(f"{script}: {n}")
    print(f"total: {sum(counts.values())}")
