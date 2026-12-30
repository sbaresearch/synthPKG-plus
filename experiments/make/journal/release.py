"""Restrict a local-model replay to the responses that actually formed the final pilot."""

import json

from .common import read, save, table


def export(source, target, *, challenge=False):
    from shutil import copyfile

    usage = []
    seen = set()
    for f in sorted(
        source.glob("*/revision-log.json" if challenge else "*/complete.json")
    ):
        root = f.parent
        for line in (root / "usage.jsonl").read_text().splitlines():
            item = json.loads(line)
            d = item["key"]
            signature = (root.name, item["stage"], d)
            if signature in seen:
                continue
            seen.add(signature)
            path = root / "calls" / item["stage"] / (d + ".json")
            value = read(path)["response"]
            if value["done_reason"] != "stop":
                raise ValueError("Incomplete output in final run")
            # Exclude prompt contents, raw histories, host paths and identifiers.
            entry = dict(
                model=value["model"],
                content=value["message"]["content"],
                input_tokens=value["prompt_eval_count"],
                output_tokens=value["eval_count"],
            )
            save(target / "responses" / (d + ".json"), entry)
            usage.append(
                dict(
                    history=root.name,
                    stage=item["stage"],
                    digest=d,
                    model=value["model"],
                    inputs=value["prompt_eval_count"],
                    outputs=value["eval_count"],
                    wall_model_seconds=value["total_duration"] / 1e9,
                )
            )
        names = (
            [
                "revision-log",
                "legacy-log",
                "formal-log",
                "gold",
                "initial",
                "final",
                "guarded",
                "guard-log",
            ]
            if challenge
            else [
                "decisions",
                "paired",
                "formal-log",
                "model-delta",
                "guard-delta",
                "guard-log",
                "duplicate-visits",
                "flexible",
                "structural-delta",
                "writer-log",
                "schedule-log",
            ]
        )
        for name in names:
            path = root / (name + ".json")
            if path.exists():
                save(target / root.name / path.name, read(path))
        for path in (root / "exclusions").glob("*.json"):
            save(target / root.name / "exclusions" / path.name, read(path))
        for path in (root / "participants").glob("*.json"):
            save(target / root.name / "participants" / path.name, read(path))
    table(target / "requests.csv", usage)
    if challenge:
        save(target / "summary.json", read(source / "summary.json"))
        for name in ("cases.csv", "check-calibration.csv", "alternate-wording.csv"):
            copyfile(source / name, target / name)
    else:
        save(target / "design.json", read(source / "design.json"))
        copyfile(source / "measurements.csv", target / "measurements.csv")
    save(target / "engine.json", read(source / "engine.json"))


def replay(source, out, *, challenge=False):
    import csv

    from .experiment import run
    from .refinement import LocalCalls

    info = {} if challenge else read(source / "design.json")
    model = read(source / "engine.json")["model"]
    for entry in csv.DictReader((source / "requests.csv").open()):
        d = entry["digest"]
        stored = read(source / "responses" / (d + ".json"))
        target = out / entry["history"] / "calls" / entry["stage"] / (d + ".json")
        save(
            target,
            {
                "response": {
                    "model": stored["model"],
                    "done_reason": "stop",
                    "prompt_eval_count": stored["input_tokens"],
                    "eval_count": stored["output_tokens"],
                    "message": {"content": stored["content"]},
                }
            },
        )
    if challenge:
        from .challenge import run as run_challenge

        result = run_challenge(
            out, lambda root: LocalCalls(root, model, replay_only=True)
        )
        if result != read(source / "summary.json"):
            raise ValueError("Challenge results differ")
        for name in ["cases.csv", "check-calibration.csv", "alternate-wording.csv"]:
            if (source / name).read_bytes() != (out / name).read_bytes():
                raise ValueError("Challenge mismatch at " + name)
        for path in source.glob("case_*/*.json"):
            if read(path) != read(out / path.relative_to(source)):
                raise ValueError("Decision mismatch at " + str(path))
        print("PASS known-error replay")
        return
    run(
        out,
        info["months"],
        info["runs"],
        lambda root: LocalCalls(
            root, model, replay_only=True, seed_offset=info.get("seed_offset", 0)
        ),
        info["profiles"][0] if len(info["profiles"]) == 1 else None,
        seed_offset=info.get("seed_offset", 0),
        protocol=info.get("protocol", 1),
    )
    if (out / "measurements.csv").read_text() != (
        source / "measurements.csv"
    ).read_text():
        raise ValueError("Measurement mismatch")
    for f in source.glob("*/*.json"):
        if f.name in [
            "paired.json",
            "decisions.json",
            "model-delta.json",
            "guard-log.json",
            "duplicate-visits.json",
            "flexible.json",
            "guard-delta.json",
            "structural-delta.json",
            "formal-log.json",
            "writer-log.json",
            "schedule-log.json",
        ] and read(f) != read(out / f.relative_to(source)):
            raise ValueError("Replay mismatch at " + str(f))
    print("PASS matched replay")
