"""Frozen crossed persona comparison. Each cell has one distinct persona and both planners."""

import argparse
import hashlib
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from journal import experiment, planning, setting
from journal.common import HERE, read, save
from journal.mini import CAP, MODEL, Api, Budget

FAMILIAR = ("frequent_traveler", "student")
NEW = ("healthcare_worker", "freelancer", "gig_worker", "expat")
COUNTRIES = ("DE", "AT", "FR")
NAMES = (
    ("Dani", "Mika", "Iris", "Kai"),
    ("Jonas", "Pia", "Luca", "Eva"),
    ("Noé", "Camille", "Léa", "Louis"),
)


def roster(replication=False):
    people = {}
    design = []
    for j, k in enumerate(FAMILIAR + NEW):
        for i, lc in enumerate(COUNTRIES):
            if replication and i != j % 3:
                continue
            key = lc + "-" + k
            n = 3 * j + i
            seed = (835027 if replication else 380001) + 107 * n
            # Study assumptions, not estimated population frequencies. All six templates
            # have the same purchase weights to avoid injecting different locale targets.
            inputs = [18 if k == "student" else 38, 1 / 3, 1 / 3, 1 / 3]
            person, plan = setting.prepare(*planning.setup(key, 3, seed, inputs=inputs))
            plan["contacts"] = {
                cid: [NAMES[i][(q + j) % 4], pair[1]]
                for q, (cid, pair) in enumerate(plan["contacts"].items())
            }
            people[key] = (person, plan, (940003 if replication else 640001) + 107 * n)
            design.append(
                dict(
                    profile=key,
                    template=k,
                    locale=lc,
                    group="transfer" if k in NEW else "familiar",
                    persona_seed=seed,
                    schedule_seed=(940003 if replication else 640001) + 107 * n,
                    city=plan["city"],
                    age=plan["age"],
                    job=plan["job"],
                    hours=inputs[0],
                )
            )
    return people, design


def design(out, replication=False, notice_policy="safeguarded"):
    cohort, roster_data = roster(replication)
    names = [f"{k}_{arm}_01" for k in cohort for arm in ["S", "P"]]
    spec = dict(months=3, runs=1, profiles=list(cohort), mode="matched", protocol=4)
    protocol = dict(
        cases=names,
        roster=roster_data,
        model=MODEL,
        cap=CAP,
        period=["2026-01-01", "2026-03-31"],
        correction="After monthly prompt preflight, scope the booking, review and payment instructions to January. Request reservations only for outstanding journeys. Keep an empty stage and log it if all three attempts yield no valid record.",
        protocol=4,
        primary_contrast="structural to revised within each natural history. Report text edits, repairs (flag to pass), introduced flags (pass to flag), newly missing evidence, unsupported questions and flags without edits separately.",
        comparators="initial S vs P within persona; initial to structural deterministic repairs. Record counts describe coverage only.",
        strata="familiar and transfer templates, three countries each. No selection on model outputs. One independent profile per cell. Do not count individual messages as independent samples.",
        exclusions="No planted errors or local pilot histories. Retain every completed pair including no edits. Explicitly document any failed generation.",
        rating="No subjective realism score until human assessment. Audit all retained edits and expose matched controls.",
        generation="Equal authored expense weights. One standard fixed meeting and trip. One writer and critic model. Same instructions for both planners. Automatic venue and absence checks. Two critic rounds at most.",
    )
    if notice_policy != "legacy":
        protocol["notice_policy"] = notice_policy
        protocol["admission"] = (
            "Allow earlier in-window invitations to current-month meetings with the same participant. Namespace IDs by requested month."
        )
    if replication:
        protocol["separate_replication"] = (
            "One fresh persona per original template, countries assigned cyclically DE, AT, FR. Same quarter, writer, planner, critic and protections as primary run. No title correction. Before running, fix contrasts as matching visit coverage and SHACL across histories, both evidence checks, flag-to-pass changes from semantic refinement, lost assessability, and order-stable preferences for every change. Count unchanged histories."
        )
    out.mkdir(exist_ok=True, parents=True)
    for name, val in [
        ("protocol", protocol),
        ("design", spec),
        ("engine", dict(provider="openai", model=MODEL)),
    ]:
        f = out / (name + ".json")
        if f.exists() and read(f) != val:
            raise ValueError("Frozen " + name + " changed")
        if not f.exists():
            save(f, val)
    if not (out / "launch.json").exists():
        save(
            out / "launch.json",
            dict(
                start=datetime.now().astimezone().isoformat(),
                files={
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in [*sorted((HERE / "journal").glob("*.py")), Path(__file__)]
                },
            ),
        )
    return cohort, names


def run(
    out,
    live=False,
    workers=4,
    replication=False,
    ledger=None,
    *,
    notice_policy="safeguarded",
    shared_budget=None,
    custom_cohort=None,
):
    if custom_cohort is None:
        cohort, names = design(out, replication, notice_policy)
    else:
        cohort = custom_cohort
        names = read(out / "protocol.json")["cases"]
    budget = (shared_budget or Budget(ledger or out)) if live else None
    stop = threading.Event()

    # RDFLib's SPARQL parser uses shared pyparsing state. Permit parallel HTTP
    # calls, serialize all local generation, parsing and validation steps.
    local = threading.Lock()

    class Calls(Api):
        def __init__(self, root, budget):
            super().__init__(root, budget)
            self.protect_cues = notice_policy == "safeguarded"
            self.notice_policy = (
                notice_policy if root.name.endswith("_P_01") else "legacy"
            )

        def __call__(self, *args):
            local.release()
            try:
                if notice_policy == "admission_only" and (
                    self.notice_policy == "legacy"
                    or not args[0].startswith(("writer-advance-", "semantic-"))
                ):
                    self.replay_only = True
                return super().__call__(*args)
            finally:
                self.replay_only = self.budget is None
                local.acquire()

    def one(name):
        if stop.is_set():
            return name
        try:
            with local:
                experiment.run(
                    out,
                    months=3,
                    runs=1,
                    models=lambda root: Calls(root, budget),
                    protocol=4,
                    only=name,
                    cohort=cohort,
                )
            print("FINISHED", name, len(list(out.glob("*/complete.json"))), flush=True)
        except Exception as exc:
            traceback.print_exc()
            if isinstance(exc, RuntimeError) or "HTTP" in str(exc):
                stop.set()
            return name

    with ThreadPoolExecutor(max_workers=workers) as pool:
        missing = [x for x in pool.map(one, names) if x]
    experiment.collect(out)
    if missing:
        raise SystemExit("Unfinished: " + str(missing))
    print("All", len(cohort), "matched pairs completed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--replication", action="store_true")
    parser.add_argument("--ledger", type=Path)
    args = parser.parse_args()
    run(args.out, args.live, args.workers, args.replication, args.ledger)
