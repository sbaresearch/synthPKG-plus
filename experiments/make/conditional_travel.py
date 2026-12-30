"""Reproduce the AT calibration and run paired country experiments without network access."""

import argparse
import csv
import gzip
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from journal.common import read, save, table
from privpkg.generator.main import _build_narrative, apply_written_behaviour
from privpkg.generator.travel import TRAVEL_SCALE, _distance_to, travel_exposure
from privpkg.namespaces import persona_scope
from privpkg.projections import (
    BackgroundKnowledge,
    build_generator_state,
    run_projections,
)
from rdflib import RDF, ConjunctiveGraph, URIRef
from travel_realism import (
    DEFAULT,
    DESIGN,
    NAMED_GRAPHS,
    PKG,
    PersonaFactory,
    S,
    check,
    digest,
    get_locale,
    strict_offline,
    trip_row,
    unique,
)

ROOT = Path(__file__).resolve().parents[2]
AT = ROOT / "experiments/make/results/travel-at-2025"
SEEDS = {"AT": DESIGN["persona_seed"], "DE": 47518292, "FR": 47518293}
ARMS = ("before", "after")


def rows(file):
    with file.open(newline="") as f:
        return list(csv.DictReader(f))


def roster(cc):
    cfg = replace(
        DEFAULT,
        timeline=dict(DEFAULT.timeline, **DESIGN["settings"]),
        calendar=dict(DEFAULT.calendar, explicit_series=True),
    )
    with strict_offline():
        fac = PersonaFactory(
            seed=SEEDS[cc], locale_config=get_locale(cc), generation_config=cfg
        )
        people = [
            fac.generate(t)
            for _ in range(DESIGN["per_template"])
            for t in DESIGN["templates"]
        ]
    check(
        len(people)
        == len({p.id for p in people})
        == len({p.seed for p in people})
        == 120,
        "Duplicate IDs or wrong size",
    )
    check(
        all(
            p.country_code == cc and p.age >= 15 and p.appt_offset_days == 0
            for p in people
        ),
        "Cohort mismatch",
    )
    check(
        set(Counter(p.archetype for p in people).values()) == {10}, "Template imbalance"
    )
    if cc == "AT":
        check(
            [(p.id, p.seed, p.archetype, p.age) for p in people]
            == [
                (x["persona"], int(x["seed"]), x["template"], int(x["age"]))
                for x in rows(AT / "personas.csv")
            ],
            "AT identities differ",
        )
    return people


def fit():
    people = {p.id: p for p in roster("AT")}
    raw = rows(AT / "trips.csv")
    factors = {}
    for band in TRAVEL_SCALE:
        x = [
            travel_exposure(
                int(t["nights"]),
                _distance_to(people[t["persona"]], t["destination"]),
                t["purpose"],
            )
            for t in raw
            if not t["exclusion"] and (t["country"] == "AT") == (band == "domestic")
        ]
        target = DESIGN["official"][band]
        factors[band] = dict(
            n=len(x),
            unscaled_mean=mean(x),
            reference=target,
            scale=round(target / mean(x), 6),
        )
        check(factors[band]["scale"] == TRAVEL_SCALE[band], "AT calibration differs")
    return factors


def freeze(root):
    lib = ROOT / "privpkg"
    files = [
        *lib.rglob("*.py"),
        *lib.rglob("*.yaml"),
        AT / "trips.csv",
        AT / "personas.csv",
        Path(__file__).resolve(),
        ROOT / "experiments/make/travel_realism.py",
        ROOT / "experiments/make/travel_analysis.py",
    ]
    plan = dict(
        files={str(f.relative_to(ROOT)): digest(f) for f in sorted(files)},
        design=DESIGN,
        seeds=SEEDS,
        arms=list(ARMS),
        calibration=fit(),
        procedure="Use the archived AT 2025 template-specific duration draws. Apply a fourth-root distance factor (75 to 1500 km, base 250) and 0.85 for family visits, scale domestic and foreign separately by AT reference mean over unrounded sample mean, round to nearest night (minimum 1). Preserve trips, purposes and departures. No tuning on Germany or France.",
        evaluation="Observed RDF from all domain projections, without post-generation QA. Repeat with the same profile/seed in each arm. Within each country, compare mean foreign minus domestic nights (primary), then foreign share for long minus short trips and components. Compare absolute gap errors to fixed external estimates and to the mean of 10,000 within-template shuffles for each arm. Paired stratified 10,000-persona-bootstrap draws, retaining non-travellers. Report eligibility changes and shared-trip sensitivity if any.",
        references="AT 2025 Statistics Austria. DE and FR Eurostat personal travel by residents. Use 2025 where both countries complete, otherwise latest preceding complete common year. Compare foreign to domestic total nights/trips and shares of foreign trips at 1-3 and 4+ nights. No refit.",
        note="The nested design describes the original AT run. Country and conditional_travel override locale, persona_seed and scheduling.",
    )
    lock = root / "freeze.json"
    if lock.exists():
        existing = read(lock)
        existing.pop("utc")
        check(existing == plan, "Source files changed after freeze")
    else:
        save(lock, dict(plan, utc=datetime.now(timezone.utc).isoformat()))
    print("Design and generator SHA-256", digest(lock), flush=True)
    return digest(lock)


def build(inputs):
    root, lock, person, arm = inputs
    folder = root / person.country_code / arm
    cfg = person.generation_config
    p = replace(
        person,
        generation_config=replace(
            cfg, realism=dict(cfg.realism, conditional_travel=arm == "after")
        ),
    )
    stamp = folder / "entries" / (p.id + ".json")
    file = folder / "graphs" / (p.id + ".nq.gz")
    if stamp.exists() and file.exists():
        info = read(stamp)
        check(
            info["lock"] == lock
            and info["profile"]["seed"] == p.seed
            and info["profile"]["sha256"] == digest(file),
            "Stale graph",
        )
        return info
    with strict_offline(), persona_scope(p):
        n = _build_narrative(p, None, None)
        apply_written_behaviour(p, n)
        state = build_generator_state(p, n, sensor_days=365)
        cg = ConjunctiveGraph()
        run_projections(
            state,
            BackgroundKnowledge(
                locale_config=p.locale_config, generation_config=p.generation_config
            ),
            cg,
        )
        g = cg.get_context(NAMED_GRAPHS["observed_pkg"])
        trips = set(g.subjects(RDF.type, PKG.Trip))
        check(trips == set(g.objects(None, PKG.hasTrip)), "Unlinked trip")
        extracted = []
        for node in sorted(trips, key=str):
            rec = trip_row(g, node, p.id, p.archetype)
            block = URIRef(str(node) + "_cal")
            check((block, RDF.type, S.Event) in g, "Missing calendar block")
            for field, prop in [("start", S.startDate), ("end", S.endDate)]:
                check(unique(g, block, prop)[:10] == rec[field], "Calendar mismatch")
                for booking in g.objects(node, PKG.hasBooking):
                    if (booking, RDF.type, S.LodgingReservation) in g:
                        check(
                            unique(g, booking, prop) == rec[field], "Booking mismatch"
                        )
            rec["km"] = int(unique(g, node, PKG.travelDistanceKm))
            extracted.append(rec)
        intervals = sorted((r["start"], r["end"]) for r in extracted)
        check(
            intervals
            == sorted((str(s), str(e)) for s, e in state.backbone.travel_blocks_raw),
            "Backbone mismatch",
        )
        check(
            all(b < c for (_, b), (c, _) in zip(intervals, intervals[1:])),
            "Overlapping trips",
        )
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(
            gzip.compress(
                cg.serialize(format="nquads", encoding="utf-8"),
                compresslevel=2,
                mtime=0,
            )
        )
        profile = dict(
            persona=p.id,
            seed=p.seed,
            template=p.archetype,
            age=p.age,
            country=p.country_code,
            observed_triples=len(g),
            trips=len(extracted),
            eligible=sum(not r["exclusion"] for r in extracted),
            sha256=digest(file),
        )
        info = dict(lock=lock, profile=profile, trips=extracted)
        save(stamp, info)
        return info


def generate(root, countries, workers):
    lock = freeze(root)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for cc in countries:
            people = roster(cc)
            jobs = [(root, lock, p, arm) for p in people for arm in ARMS]
            results = []
            for i, rec in enumerate(pool.map(build, jobs, buffersize=2 * workers), 1):
                results.append(rec)
                if i % 20 == 0 or i == 2:
                    print(cc, i // 2, "paired histories", flush=True)
            for j, arm in enumerate(ARMS):
                group = results[j::2]
                folder = root / cc / arm
                table(folder / "personas.csv", [x["profile"] for x in group])
                table(folder / "trips.csv", [t for x in group for t in x["trips"]])
            if cc == "AT":
                for file, cols in [
                    (
                        "personas.csv",
                        (
                            "persona",
                            "seed",
                            "template",
                            "age",
                            "country",
                            "observed_triples",
                            "trips",
                            "eligible",
                        ),
                    ),
                    ("trips.csv", tuple(rows(AT / "trips.csv")[0])),
                ]:

                    def key(path):
                        return [tuple(x[f] for f in cols) for x in rows(path / file)]

                    check(
                        key(AT) == key(root / "AT/before"), f"Baseline mismatch {file}"
                    )
                print(
                    "All AT profiles, observed graph sizes and trip rows match the archive.",
                    flush=True,
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("countries", nargs="*")
    parser.add_argument("--workers", type=int, default=5)
    opts = parser.parse_args()
    generate(opts.out, opts.countries, opts.workers)
