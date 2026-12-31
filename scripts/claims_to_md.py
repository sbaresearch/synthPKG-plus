#!/usr/bin/env python3
"""Generate docs/paper-claims.md from docs/paper-claims.json (offline, stdlib only).

Usage: python3 scripts/claims_to_md.py [claims.json] [out.md]
"""
import json
import sys
from collections import Counter, OrderedDict
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else DOCS / "paper-claims.json"
DST = Path(sys.argv[2]) if len(sys.argv) > 2 else DOCS / "paper-claims.md"

EXPERIMENTS = {
    "E1": "PKG-100 CQ coverage and semantic consistency (main 5.1)",
    "E2": "Changes in daily life across three years (main 5.2; supp S4)",
    "E3": "Effects of LLM-guided refinement on PKG-6x4 (main 5.3; supp S4)",
    "E4": "Computational requirements (main 5.4; supp S5)",
    "E5": "PKG-100 details (supp S1)",
    "E6": "Ontology counts and v1.0 compatibility (supp S1; main Table ontologyStats)",
    "E7": "Four-person CQ reference scenario (supp S1)",
    "E8": "Controlled experiments (supp S2)",
    "E9": "P-ContextBench comparison (supp S2)",
    "E10": "Scheduling experiment (supp S3)",
    "E11": "Travel duration and destination (supp S6)",
    "E12": "Human assessment (supp S5; results in the paper, inputs withheld)",
}
STATUSES = ["pass", "unmapped", "timing", "out_of_scope", "withheld"]


def cell(text):
    text = "" if text is None else str(text)
    return text.replace("|", "\\|").replace("\n", " ")


def main():
    claims = json.loads(SRC.read_text(encoding="utf-8"))
    by_status = Counter(c["status"] for c in claims)
    lines = [
        "# Paper claims (SynthPKG+ paper)",
        "",
        "Generated from `docs/paper-claims.json` by `scripts/claims_to_md.py`. Do not edit by hand.",
        "",
        "Each row is one distinct reported number (table cell or in-text number). Repeated mentions share one row "
        "and list several locations. Status values: **pass** (a committed result file or the reproduction scripts "
        "recompute the value and it equals the paper value at paper precision), **unmapped** (nothing committed "
        "computes it), **timing** (hardware-dependent time), **out_of_scope** (not checked here), **withheld** (E12 human assessment: reported in the paper; inputs confidential). "
        "E1-E12 are internal claim IDs of this repository (the paper uses section names). "
        "`reproduce_class` of an unmapped claim: a = small new script from shipped data/code (method in note), b = rule-based offline regeneration, c = cannot reproduce (reason in note). "
        "`evidence_kind` is result (committed output file), config (input setting in a config/data file), code_literal (input literal in source code, see config_file) or narrative (README prose only). Result paths are relative to the repository root. "
        "The cohort drivers write to `runs/...`; the files under `results/pkg-100-social/` are renamed copies of their outputs (hashes equal the zip `reference/`). "
        "`--assess` runs from the repository root (`bash run-study.sh --assess --out runs/recheck`); `--verify` runs from the unpacked `PKG-6x4-reproduction.zip` root; `runs/cq-final` is not committed (committed copy: `results/cq/`). "
        "",
        "## Summary",
        "",
        f"Total claims: {len(claims)}",
        "",
        "| Status | Count |",
        "|---|---:|",
    ]
    for s in STATUSES:
        lines.append(f"| {s} | {by_status.get(s, 0)} |")
    lines += ["", "| Experiment | Description | Claims | " + " | ".join(STATUSES) + " |", "|---|---|---:" + "|---:" * (len(STATUSES) + 0) + "|"]
    for e, desc in EXPERIMENTS.items():
        sub = [c for c in claims if c["experiment"] == e]
        k = Counter(c["status"] for c in sub)
        lines.append(f"| {e} | {cell(desc)} | {len(sub)} | " + " | ".join(str(k.get(s, 0)) for s in STATUSES) + " |")
    cls = Counter(c.get("reproduce_class") for c in claims if c["status"] in ("unmapped",))
    lines += ["", "Reproduce class of unmapped claims: " + ", ".join(f"{k} {v}" for k, v in sorted(cls.items(), key=lambda x: str(x[0]))), ""]
    for title, st in (("Unmapped claims", "unmapped"),):
        sub = [c for c in claims if c["status"] == st]
        lines += ["", f"## {title} ({len(sub)})", ""]
        if not sub:
            lines.append("None.")
            continue
        lines += ["| ID | Class | Location | Claim | Value | Note |", "|---|---|---|---|---|---|"]
        for c in sub:
            lines.append(f"| {c['id']} | {c.get('reproduce_class') or ''} | {cell(c['source'])}: {cell(c['location'])} | {cell(c['text'])} | {cell(c['value'])} | {cell(c.get('note'))} |")
    for e, desc in EXPERIMENTS.items():
        sub = [c for c in claims if c["experiment"] == e]
        if not sub:
            continue
        drivers = OrderedDict()
        for c in sub:
            d = c.get("driver")
            if d and d not in drivers:
                drivers[d] = f"D{len(drivers) + 1}"
        lines += ["", f"## {e}: {desc}", ""]
        if drivers:
            lines.append("Drivers (offline commands; see the driver column):")
            lines.append("")
            for d, tag in drivers.items():
                lines.append(f"- {tag}: `{cell(d)}`")
            lines.append("")
        lines += ["| ID | Src | Location | Claim | Value | Precision | Status | Driver | Result file (key) | Note |", "|---|---|---|---|---|---|---|---|---|---|"]
        for c in sub:
            rf = cell(c.get("result_file") or c.get("config_file")) or ""
            if rf and c.get("result_key"):
                rf += f" (`{cell(c['result_key'])}`)"
            lines.append(
                f"| {c['id']} | {c['source']} | {cell(c['location'])} | {cell(c['text'])} | {cell(c['value'])} | "
                f"{cell(c['precision'])} | {c['status']} | {drivers.get(c.get('driver'), '')} | {rf} | {cell(c.get('note'))} |"
            )
    DST.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {DST} ({len(claims)} claims)")


if __name__ == "__main__":
    main()
