"""Two paired checks. Re-test frozen inputs, then test on new instances and paraphrases."""

import hashlib
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from . import comparison, coordinated, holdout, refinement, repair, semantic
from .common import HERE, read, save

FRESH = [
    ("AT-academic_researcher", 6, ["Ada", "Milan", "Rita", "Hugo"]),
    ("FR-student", 9, ["Anaïs", "Léo", "Noé", "Claire"]),
]


def fresh(seed, rep):
    plan, rows, labels = holdout.make(seed, rep, designs=FRESH)
    idx = {r["id"]: r for r in rows}
    for l in labels:
        kind, bad = l["category"], l["error"]
        msg = idx[l["children"][-1]]
        if kind == "name":
            n = plan["contacts"][l["other"] if bad else l["who"]][0]
            msg["text"] = (
                f"Only {n} will be on the other end of the call. Have your notes to hand."
                if rep == 1
                else f"The person you will speak to is {n}. Save the notes for later."
            )
        elif kind == "date":
            d = datetime.fromisoformat(l["date"]) + timedelta(
                days=(2 if rep == 1 else -2) if bad else 0
            )
            msg["text"] = (
                f"Please skim the agenda. We are meeting on {d:%d %B %Y} at {l['time']}."
                if rep == 1
                else f"I have us down for {l['time']} on {d:%d %B %Y}. The agenda is in your inbox."
            )
        elif kind == "attendance":
            if rep == 1:
                msg["text"] = (
                    "You are required in the auditorium for the video discussion. Have the slides ready."
                    if bad
                    else "The auditorium is available if convenient. Show your slides online from wherever you are."
                )
            else:
                msg["text"] = (
                    "For the virtual meeting, coming to the laboratory in person is compulsory. Have the slides available."
                    if bad
                    else "The laboratory is one option for logging in to the virtual meeting. Have the slides available."
                )
    return plan, rows, labels


def digest(paths):
    return "".join(
        hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n" for p in paths
    )


def prepare(out, part, seed):
    spec = dict(
        part=part,
        seed=seed,
        protocols=[3, 4],
        rounds=[3, 2],
        pairs=2,
        categories=holdout.CATEGORIES,
        model="qwen3:14b",
        seed_offset=33600,
    )

    def freeze(path, value):
        if path.exists() and read(path) != value:
            raise ValueError(f"Different experiment at {path}")
        save(path, value)

    freeze(out / "design.json", spec)
    for rep in [1, 2]:
        root = out / f"set_{rep:02}"
        if part == "regression":
            ref = HERE / "results/validation-v3" / root.name
            plan, rows, labels = [
                read(ref / (s + ".json")) for s in ("profile", "input", "oracle")
            ]
        else:
            plan, rows, labels = fresh(seed, rep)
        if not all(holdout.passes(l, plan, rows) != l["error"] for l in labels):
            raise ValueError("Invalid fixture")
        for key, val in [("profile", plan), ("input", rows), ("oracle", labels)]:
            freeze(root / (key + ".json"), val)
    paths = sorted(out.glob("set_*/*.json"))
    fingerprint = "".join(
        hashlib.sha256(p.read_bytes()).hexdigest()
        + "  "
        + str(p.relative_to(out))
        + "\n"
        for p in paths
    )
    (out / "inputs.sha256").write_text(fingerprint)
    (out / "method.sha256").write_text(
        digest(sorted(Path(__file__).parent.glob("*.py")))
    )


def evaluate(out, *, offline=False):
    for rep in [1, 2]:
        root = out / f"set_{rep:02}"
        plan = read(root / "profile.json")
        raw = read(root / "input.json")
        for method in ["previous", "updated"]:
            d = root / f"{method}_{rep:02}"
            baseline = method == "previous"
            regression = read(out / "design.json")["part"] == "regression"
            ref = HERE / "results/validation-v3" / root.name / f"updated_{rep:02}"
            if baseline and regression:
                for p in ref.glob("calls/*/*.json"):
                    save(d / p.relative_to(ref), read(p))
            print(out.name, d.name, flush=True)
            structural, formal = coordinated.resolve(plan, raw)
            call = refinement.LocalCalls(
                d,
                "qwen3:14b",
                replay_only=offline or (baseline and regression),
                seed_offset=33600,
            )
            edited, decision = (repair if baseline else semantic).refine(
                plan, structural, call
            )
            final, veto = repair.guard_messages(
                plan, structural, edited, written_dates=not baseline
            )
            for name, val in [
                ("structural", structural),
                ("formal-log", formal),
                ("model", edited),
                ("decisions", decision),
                ("final", final),
                ("guard-log", veto),
            ]:
                if baseline and regression and read(ref / (name + ".json")) != val:
                    raise ValueError("Regression mismatch: " + name)
                save(d / (name + ".json"), val)
    return holdout.score(out)


def run(out):
    for part in ["regression", "fresh"]:
        root = out / part
        seed = (
            read(root / "design.json")["seed"]
            if (root / "design.json").exists()
            else (
                read(HERE / "results/validation-v3/design.json")["seed"]
                if part == "regression"
                else secrets.randbelow(10**8)
            )
        )
        prepare(root, part, seed)
    for part in ["regression", "fresh"]:
        print(evaluate(out / part), flush=True)


def replay(source, out):
    for part in ["regression", "fresh"]:
        original = source / part
        root = out / part
        prepare(root, part, read(original / "design.json")["seed"])
        for f in original.glob("set_*/*/calls/*/*.json"):
            save(root / f.relative_to(original), read(f))
        evaluate(root, offline=True)
        for f in [
            *original.glob("set_*/*.json"),
            *original.glob("set_*/*/*.json"),
            original / "design.json",
            original / "summary.csv",
            original / "paired-cases.csv",
            original / "inputs.sha256",
        ]:
            if f.read_bytes() != (root / f.relative_to(original)).read_bytes():
                raise ValueError(str(f))
        print("PASS", part)


def export(source, target):
    for part in ["regression", "fresh"]:
        comparison.export_validation(source / part, target / part)
