"""Frozen twelve-person confirmation. The default run is offline and never buys inference."""

import argparse
import hashlib
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "synthpkg"))
os.environ["SYNTHPKG_NO_DOTENV"] = "1"
os.environ["SYNTHPKG_ALLOW_NO_OSM"] = "1"
import evidence_ablation
import evidence_audit
import matched_report
import transfer
from journal import planning, setting
from journal.common import read, save
from journal.mini import CAP, MODEL, Budget
from message_audit import JUDGE

COHORT = "confirmation"
PLAN = {
    "design": "Twelve fresh personas. Two per template, four per locale. Omit the six locale-template combinations used in the earlier replication. Same quarter, inputs and four contacts across both planners for a person. Keep every generated pair and all histories with no changes. No planted errors or previous completions. No selection on output quality.",
    "seeds": "For j=template index and i=country index in transfer.py, n=3j+i. Persona 1753027+107n, S schedule 1940003+107n. Advance persona seed by 10000 only for exact (template,locale,age,city,job) duplicates of a previous matched persona. Fixed quarter 2026-01-01 to 2026-03-31.",
    "method": "S and P, standard mixed-record critic with two rounds maximum. P requests invitations in groups of at most 12 meetings. Physical meeting visits in groups of 24, then outstanding links only in groups of 8 and 4. Log first pass coverage and all retries. Never synthesize missing visits from calendar data. Same weekday and platform veto for every text condition after ordinary guards.",
    "primary": "Within each of the 24 standard histories compare messages after deterministic corrections with the same messages after retained LLM edits. Both orders must agree for a yes to no contradiction to count as a repair, or a no to yes change to count as a regression. Report per-history repairs minus regressions and usefulness wins minus losses separately, including no-edit histories, raw edits and ties. No pooling with earlier data. Show sensitivity to excluding each history.",
    "additional": "Assess initial SHACL, visit matches, shared meetings linked to messages, overlap and both reference answers. Report rule changes separately for initial to structural and structural to revised. Report newly unassessable cases and loss of supporting links. Independently check weekday against meeting date, scheduled platform retained and in-person invitations saying online. Count guard vetoes and log examples separately from LLM repairs.",
    "ablation": "Repeat A text only, B text with calendar, C also pre-writer topic on identical post-rule messages and masks. Same factual vetoes. Evaluate B minus A and C minus B for net preference and net repair rates per 100 messages. Equal history weight, average S/P per persona. Paired persona bootstrap 10000 draws with replacement, seed 310726, percentile limits 2.5/97.5. Exploratory, without model-draw uncertainty. Differences from standard are descriptive only.",
    "audit": "Fresh GPT-4.1 mini calls on edits in both presentation orders, blind to method and revision labels, with scheduled topic and calendar. Reuse an identical candidate within the same history across conditions. One unchanged pair per history where possible. Separate single-version contradiction screen of all messages, never both versions together. Model judgments do not establish human plausibility.",
    "recovery": "Resume identical requests after technical failures. No changes after the freeze. Report incomplete cases. No post hoc substitution of participants, prompts or models.",
    "model": MODEL,
    "judge": JUDGE,
    "cap_usd": CAP,
    "period": ["2026-01-01", "2026-03-31"],
    "notice_policy": "safeguarded",
    "protocol": 4,
}


def roster():
    cohort = {}
    design = []
    previous = [
        r
        for c in ("main", "replication")
        for r in read(HERE / "results" / "matched" / c / "protocol.json")["roster"]
    ]
    used = {(r["profile"], r["age"], r["city"], r["job"]) for r in previous}
    for j, k in enumerate(transfer.FAMILIAR + transfer.NEW):
        for i, lc in enumerate(transfer.COUNTRIES):
            if i == j % 3:
                continue
            key = f"{lc}-{k}"
            n = j * 3 + i
            seed = 1753027 + 107 * n
            schedule = 1940003 + 107 * n
            inputs = [18 if k == "student" else 38, 1 / 3, 1 / 3, 1 / 3]
            for _ in range(100):
                person, p = setting.prepare(
                    *planning.setup(key, 3, seed, inputs=inputs)
                )
                signature = (key, p["age"], p["city"], p["job"])
                if signature not in used:
                    break
                seed += 10000
            else:
                raise ValueError("No distinct profile")
            assert seed not in {r["persona_seed"] for r in previous}
            used.add(signature)
            p["contacts"] = {
                cid: [transfer.NAMES[i][(q + j) % 4], pair[1]]
                for q, (cid, pair) in enumerate(p["contacts"].items())
            }
            cohort[key] = (person, p, schedule)
            design.append(
                dict(
                    profile=key,
                    template=k,
                    locale=lc,
                    group="confirmation",
                    persona_seed=seed,
                    schedule_seed=schedule,
                    age=p["age"],
                    city=p["city"],
                    job=p["job"],
                    hours=inputs[0],
                )
            )
    assert len(cohort) == 12
    return cohort, design


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def hashes():
    files = [
        *sorted((HERE / "journal").glob("*.py")),
        *sorted((HERE.parent / "synthpkg/privpkg").rglob("*.py")),
        *sorted((HERE.parent / "synthpkg/privpkg/config").rglob("*.yaml")),
        *[
            HERE / n
            for n in (
                "confirmation.py",
                "transfer.py",
                "evidence_ablation.py",
                "evidence_audit.py",
                "matched_report.py",
                "message_audit.py",
                "boundary_run.py",
                "requirements.txt",
            )
        ],
        *[
            HERE / "results" / "matched" / c / "protocol.json"
            for c in ("main", "replication")
        ],
    ]
    return {str(p.relative_to(HERE.parent)): digest(p) for p in files}


def freeze(base):
    src = base / COHORT
    src.mkdir(exist_ok=False, parents=True)
    cohort, roster_data = roster()
    save(
        src / "protocol.json",
        dict(
            **PLAN,
            roster=roster_data,
            cases=[f"{k}_{a}_01" for k in cohort for a in ("S", "P")],
        ),
    )
    save(
        src / "design.json",
        dict(months=3, runs=1, profiles=list(cohort), mode="matched", protocol=4),
    )
    save(src / "engine.json", dict(provider="openai", model=MODEL))
    save(base / "inputs.json", {k: p for k, (_, p, _) in cohort.items()})
    save(
        base / "freeze.json",
        dict(
            utc=datetime.now(timezone.utc).isoformat(),
            files=hashes(),
            inputs={
                str(f.relative_to(base)): digest(f)
                for f in [
                    src / "protocol.json",
                    src / "design.json",
                    src / "engine.json",
                    base / "inputs.json",
                ]
            },
        ),
    )
    (base / "freeze.sha256").write_text(digest(base / "freeze.json") + "\n")
    print("Frozen", digest(base / "freeze.json"), len(cohort), "matched personas")


def verify(base):
    assert digest(base / "freeze.json") == (base / "freeze.sha256").read_text().strip()
    lock = read(base / "freeze.json")
    assert hashes() == lock["files"], "Frozen method changed"
    assert all(digest(base / k) == v for k, v in lock["inputs"].items())
    cohort, design = roster()
    assert design == read(base / COHORT / "protocol.json")["roster"]
    import json

    assert json.loads(json.dumps({k: p for k, (_, p, _) in cohort.items()})) == read(
        base / "inputs.json"
    )
    return cohort


def run(base, live=False, workers=10):
    people = verify(base)
    budget = Budget(base, max_attempts=3500) if live else None
    transfer.run(
        base / COHORT,
        live,
        workers,
        notice_policy="safeguarded",
        shared_budget=budget,
        custom_cohort=people,
    )
    matched_report.report(base / COHORT, base / "scores", verify=True)
    verify(base)
    tasks = [
        (h, a)
        for h in sorted((base / COHORT).glob("*_01"))
        for a in evidence_ablation.CONDITIONS
    ]
    assert len(tasks) == 72
    random.Random(2626).shuffle(tasks)
    with ThreadPoolExecutor(workers) as pool:
        futures = [
            pool.submit(evidence_ablation.run_one, base, COHORT, h, a, budget, True)
            for h, a in tasks
        ]
        for j, f in enumerate(as_completed(futures)):
            print("Ablation", j + 1, *f.result(), flush=True)
    for h in sorted((base / COHORT).glob("*_01")):
        assert (
            len(
                {
                    tuple(
                        read(base / "ablation" / COHORT / a / h.name / "complete.json")[
                            "reviewed"
                        ]
                    )
                    for a in evidence_ablation.CONDITIONS
                }
            )
            == 1
        )
    verify(base)
    evidence_audit.run(base, live, workers, cohorts=(COHORT,), independent=True)
    verify(base)
    print("All confirmation stages completed with frozen method")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--freeze", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    if a.freeze:
        freeze(a.base)
    elif a.verify:
        verify(a.base)
    else:
        run(a.base, a.live, a.workers)
