"""Link existing work events across dated histories and annotate the sampled decisions."""

from __future__ import annotations

import argparse
import shutil
import itertools
import json
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path
from rdflib import Graph
from cohort_design import read, day as day
from privpkg.generator import social_temporal as temporal
from privpkg.generator.social_temporal import (
    overlaps,
    query as query,
    emit,
    choose_legacy as choose,
)
from cohort_generate import digest, stamp
from longitudinal_run import write
from privpkg.generator.main import _write_sorted_nquads
from privpkg.namespaces import NAMED_GRAPHS as NG, PRIVPKG as P, SCHEMA as S
from privpkg.offline import activate

OBS = b" <" + str(NG["observed_pkg"]).encode() + b"> ."
DAY = timedelta(days=1)


def sources(root):
    cfg = read(root / "cohort.yaml")
    data = read(root / "longitudinal.yaml")
    names = [root / f"long{i:02}" for i in range(1, len(data["profiles"]) + 1)]
    if {p.parent for p in root.glob("long*/receipt.json")} != set(names):
        raise ValueError("Unexpected or missing histories")
    return cfg, names


def calendar(folder, plan, modes, extended=False):
    raw = (folder / "history.nq").read_bytes()
    receipt = json.loads((folder / "receipt.json").read_text())
    if digest(folder / "history.nq") != receipt["sha256"]:
        raise ValueError("Unexpected history digest")
    predicates = {
        x.n3().encode()
        for x in (
            S.startDate,
            S.endDate,
            P.hasEvent,
            P.eventCategory,
            P.meetingMode,
            P.travelDeparture,
            P.travelReturn,
        )
    }
    if extended:
        predicates.update(x.n3().encode() for x in temporal.INDEX_TERMS)
    lines = [
        line[: -len(OBS)] + b" ."
        for line in raw.splitlines()
        if line.endswith(OBS) and line.split(b" ", 2)[1] in predicates
    ]
    g = Graph().parse(data=b"\n".join(lines), format="nt")
    return temporal.read_calendar(g, plan, modes, extended=extended)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--policy",
        type=Path,
        help="Override meeting modes and enable dated contact and communication sampling",
    )
    args = parser.parse_args()
    root = args.out
    policy = temporal.load_policy(args.policy) if args.policy else None
    if policy:
        if (root / "social-policy.yaml").resolve() != args.policy.resolve():
            shutil.copyfile(args.policy, root / "social-policy.yaml")
    elif (root / "social-policy.yaml").exists():
        raise ValueError(
            "This run has an extended policy. Supply --policy or use a clean directory."
        )
    activate()
    tic, cpu, started = time.perf_counter(), time.process_time(), stamp()
    cfg, folders = sources(root)
    people = [json.loads((folder / "plan.json").read_text()) for folder in folders]
    cap = read(root / "social-settings.yaml")["links"]["colleague_meeting_count"]
    if type(cap) is not int or cap < 0:
        raise ValueError("Invalid colleague meeting count")
    pairs = [(a, b) for a, b in itertools.combinations(people, 2) if list(overlaps(a, b))]
    linked = {p["id"] for pair in pairs for p in pair}
    modes = policy["modes"] if policy else cfg["linking"]["modes"]
    schedules = {
        p["id"]: calendar(folder, p, modes, extended=bool(policy))
        for folder, p in zip(folders, people)
        if p["id"] in linked
    }
    if policy:
        for p in people:
            if p["id"] in schedules:
                p["name"] = schedules[p["id"]]["name"]
        plan = temporal.plan_links(people, schedules, cfg["seed"], cap, policy)
    else:
        ledger, events = choose(people, schedules, cfg["seed"], cap)
        plan = dict(directions=ledger, events=events)
    write(root / "link-plan.json", plan)
    selected = plan["events"]
    ds = emit(people, selected, plan.get("contacts", ()), plan.get("interactions", ()))
    if len(ds):
        _write_sorted_nquads(ds, root / "links.nq")
    else:
        (root / "links.nq").write_bytes(b"")
    timing = dict(
        started_utc=started,
        finished_utc=stamp(),
        wall_s=time.perf_counter() - tic,
        cpu_s=time.process_time() - cpu,
        workers=1,
        eligible_pairs=len(pairs),
        pairs_with_event=len({tuple(sorted((e["host"], e["guest"]))) for e in selected}),
        meetings=len(selected),
        participants=len({e[k] for e in selected for k in ("host", "guest")}),
        observed=len(ds.graph(NG["observed_pkg"])),
        annotations=len(ds.graph(NG["benchmark_annotations"])),
        sha256=digest(root / "links.nq"),
        source_sha256=digest(Path(__file__)),
    )
    timing.update(engine_sha256=digest(Path(temporal.__file__)), modes=modes)
    if policy:
        timing.update(
            policy_sha256=digest(root / "social-policy.yaml"),
            contacts=len(plan["contacts"]),
            by_mode=Counter(e["mode"] for e in selected),
            communications=Counter(e["kind"] for e in plan["interactions"]),
        )
    write(root / "link-run.json", timing)
    print(timing)


if __name__ == "__main__":
    main()
