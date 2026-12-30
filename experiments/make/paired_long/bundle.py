"""Pack the verified experimental snapshots and a separate offline reproduction kit."""

import argparse
from pathlib import Path

from paired_long.base import HERE, read, save
from paired_long.batch import BASE, ROOT
from paired_long.release import exports, package
from paired_long.text_gate import guard


def datasets(dest, ids):
    metrics, tables, charges = exports(dest, ids)
    data = {
        name: dest / name for name in ("outcomes.csv", "transitions.csv", "costs.csv")
    }
    data["README.md"] = HERE / "DATA.md"
    data["configuration/longitudinal.yaml"] = HERE.parent / "config/longitudinal.yaml"
    data["configuration/pilot.json"] = HERE / "pilot.json"
    data["ontology/synthpkg.ttl"] = BASE / "ontology/synthpkg.ttl"
    for name in ("shapes", "shapes-venues", "shapes-timeline"):
        data["ontology/" + name + ".ttl"] = BASE / "ontology" / (name + ".ttl")
    manifest = []
    for key in ids:
        root = ROOT / key
        for arm in ("Rule", "LLM"):
            f = root / arm / key
            assert not guard(
                read(f / "message-review.json"),
                read(f / "view.json"),
                read(root / "environment.json"),
            )
            snapshots = read(f / "snapshot-audit.json")
            for version in ("before", "after"):
                name = f"{arm}/{version}/{key}.nq"
                data[name] = f / (version + ".nq")
                row = snapshots[version]
                manifest.append(
                    dict(
                        path=name,
                        sha256=row["sha256"],
                        graphs=row["graphs"],
                        shacl_violations=row["shacl"]["violations"],
                    )
                )
            for name in (
                "design",
                "day-comparison",
                "changes",
                "blind-calendar",
                "blind-messages",
                "snapshot-audit",
                "snapshot-diff",
                "calendar-applied",
                "message-export-checks",
            ):
                file = f / (name + ".json")
                if file.exists():
                    data[f"evaluation/{key}/{arm}/{file.name}"] = file
    save(dest / "manifest.json", manifest)
    data["manifest.json"] = dest / "manifest.json"
    package(dest / "SynthPKG-Longitudinal-6.zip", data)


def kit(dest, ids):
    files = {"README.md": HERE / "README.md"}
    for rel in [
        "privpkg",
        "ontology",
        "assets",
        "experiments/make/journal",
        "experiments/make/paired100",
        "experiments/make/paired_long",
        "experiments/make/config",
    ]:
        for p in (BASE / rel).rglob("*"):
            if (
                p.is_file()
                and not p.is_symlink()
                and "__pycache__" not in p.parts
                and not p.name.startswith(".")
            ):
                files[str(p.relative_to(BASE))] = p
    for name in ("LICENSE", "LICENSE-DATA", "NOTICE", "pyproject.toml"):
        files[name] = BASE / name
    for name in (
        "matched_report",
        "message_audit",
        "behavioural_pilot",
        "behavioural_focus",
        "behavioural_cross",
        "full_behaviour",
        "journal_v5",
        "longitudinal_audit",
        "longitudinal_summary",
        "longitudinal_design",
        "longitudinal_run",
        "test_paired_long",
        "test_longitudinal",
        "test_longitudinal_config",
    ):
        files["experiments/make/" + name + ".py"] = HERE.parent / (name + ".py")
    files["experiments/make/requirements.txt"] = HERE.parent / "requirements.txt"
    for key in ids:
        root = ROOT / key
        for rel in ("Rule", "LLM"):
            f = root / rel / key
            for file in f.glob("*.json"):
                files[f"runs/long-paired-v2/{key}/{rel}/{key}/{file.name}"] = file
            for name in ("summary.json", "longitudinal.yaml"):
                files[f"runs/long-paired-v2/{key}/{rel}/{name}"] = f.parent / name
            for name in ("unchanged", "first_only", "history"):
                files[f"runs/long-paired-v2/{key}/{rel}/{key}/{name}.nq"] = f / (
                    name + ".nq"
                )
        for path in (
            "environment.json",
            "recurrence.json",
            "timing.jsonl",
            "plans.json",
            "proposal-rejections.json",
        ):
            files[f"runs/long-paired-v2/{key}/{path}"] = root / path
        for sub in ("provider", "calls"):
            for path in (root / sub).rglob("*"):
                if path.is_file() and path.suffix in (".json", ".jsonl"):
                    files[
                        f"runs/long-paired-v2/{key}/" + str(path.relative_to(root))
                    ] = path
    for arm in ("Rule", "LLM"):
        for name in ("view.json", "message-review.json"):
            rel = f"runs/french-parent/{arm}/long03/{name}"
            files[rel] = BASE / rel
        files["runs/long-paired-v2/long03/diagnostic-old-" + arm + ".json"] = (
            ROOT / "long03" / ("diagnostic-old-" + arm + ".json")
        )
    files["runs/french-parent/environment.json"] = (
        BASE / "runs/french-parent/environment.json"
    )
    for name in ("message-review.json", "blind-messages.json", "snapshot-diff.json"):
        files["development/healthcare/" + name] = (
            ROOT / "long02/development/emil" / name
        )
    files["development/client-visits/initial-audit.json"] = (
        ROOT / "long05/development/unclassified-client/long05/audit.json"
    )
    files["development/early-planning/plans.json"] = (
        ROOT / "long03/development/plans.json"
    )
    files["verification/tests.log"] = ROOT / "log/current-tests.log"
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        import os

        token = os.getenv(key)
        if token and len(token) > 10:
            for n, path in files.items():
                if path.suffix != ".nq" and token.encode() in path.read_bytes():
                    raise ValueError(f"Unexpected secret in {n}")
    package(dest / "SynthPKG-Longitudinal-Reproduction.zip", files)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("destination", type=Path)
    ap.add_argument("--kit-only", action="store_true")
    ap.add_argument("--data-only", action="store_true")
    args = ap.parse_args()
    ids = [f"long{i:02}" for i in range(1, 7)]
    if not args.kit_only:
        datasets(args.destination, ids)
    if not args.data_only:
        kit(args.destination, ids)
