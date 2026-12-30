"""Independent, offline travel diagnostic. Run from the repository root with PYTHONPATH=.:experiments/make."""

import argparse
import gzip
import hashlib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path

from journal.common import read, save, table
from privpkg.config.generation_config import DEFAULT_GEN_CONFIG as DEFAULT
from privpkg.config.locale_config import get_locale
from privpkg.generator.main import _build_narrative, generate_persona
from privpkg.generator.personas import PersonaFactory
from privpkg.geo.gazetteer import country_code, lookup
from privpkg.namespaces import NAMED_GRAPHS
from privpkg.namespaces import PRIVPKG as PKG
from privpkg.namespaces import SCHEMA as S
from privpkg.offline import strict_offline
from rdflib import RDF, ConjunctiveGraph

DESIGN = dict(
    year=2025,
    locale="AT",
    templates=sorted(DEFAULT.archetypes),
    per_template=10,
    persona_seed=47518291,
    permutation_seed=983051,
    bootstrap_seed=291751,
    draws=10000,
    eligible_purposes=["leisure", "family"],
    inclusion="One unique observed overnight trip starting and ending in 2025 with known destination country.",
    unit="Trip weighted. Retain all personas when resampling within profile templates.",
    primary="Mean nights abroad minus mean domestic nights.",
    secondary="Percentage travelling abroad among trips of 4+ nights minus percentage among trips of 1-3 nights.",
    null="Randomly permute eligible trip lengths within each template, preserving destinations and template composition.",
    sensitivity="Report boundary clipping and template counts. Report the two-sided permutation tail relative to the conditional mean.",
    source="https://www.statistik.at/fileadmin/publications/Reiseverhalten-2025_barr.pdf#page=12",
    official=dict(
        domestic=3.2,
        abroad=6.8,
        night_gap=3.6,
        short_abroad_pct=34.4,
        long_abroad_pct=73.0,
        abroad_gap_pp=38.6,
    ),
    settings=dict(
        anchor_date="2025-01-01",
        birthday_base_year=2025,
        window_days=365,
        persona_offset_max_days=0,
        use_osm=False,
        sensor_days=365,
    ),
    scheduling="Regular offline SynthPKG, explicit series identifiers, no travel parameter overrides.",
)


def check(test, why):
    if not test:
        raise ValueError(why)


def unique(g, s, p):
    value = g.value(s, p, any=False)
    check(value is not None, f"Missing {p} for {s}")
    return str(value)


def trip_row(g, node, person, template):
    start = date.fromisoformat(unique(g, node, S.startDate))
    end = date.fromisoformat(unique(g, node, S.endDate))
    nights = (end - start).days
    check(nights >= 0, f"Negative duration {node}")
    label = unique(g, node, PKG.destination)
    purpose = unique(g, node, PKG.travelPurpose)
    city = lookup(label)
    declared = country_code(label.rsplit(", ", 1)[-1]) if ", " in label else None
    if declared and city:
        check(declared == city.cc, f"Destination mismatch {label}")
    country = declared or (city.cc if city else "")
    reason = ""
    if purpose not in DESIGN["eligible_purposes"]:
        reason = "purpose_" + purpose
    elif not nights:
        reason = "day_trip"
    elif start.year != DESIGN["year"] or end.year != DESIGN["year"]:
        reason = "outside_window"
    elif not country:
        reason = "unknown_destination"
    return dict(
        persona=person,
        template=template,
        trip=str(node),
        purpose=purpose,
        destination=label,
        country=country,
        start=str(start),
        end=str(end),
        nights=nights,
        exclusion=reason,
    )


def build(inputs):
    root, p = inputs
    with strict_offline():
        file = root / "graphs" / (p.id + ".nq.gz")
        stamp = root / "entries" / (p.id + ".json")
        if stamp.exists() and file.exists():
            info = read(stamp)
            check(
                info["profile"]["seed"] == p.seed
                and info["profile"]["sha256"] == digest(file),
                "Stale graph",
            )
            return info
        cg = ConjunctiveGraph()
        generate_persona(p, cg, _build_narrative(p, None, None), sensor_days=365)
        obs = cg.get_context(NAMED_GRAPHS["observed_pkg"])
        trips = set(obs.subjects(RDF.type, PKG.Trip))
        check(trips == set(obs.objects(None, PKG.hasTrip)), f"Unlinked trip in {p.id}")
        rows = [
            trip_row(obs, node, p.id, p.archetype) for node in sorted(trips, key=str)
        ]
        # Transactions and donations can also recur. Only calendar events belong to meeting series.
        recurring = {
            e
            for e, v in obs.subject_objects(PKG.isRecurring)
            if v.toPython() is True and (e, RDF.type, S.Event) in obs
        }
        links = list(obs.subject_objects(S.superEvent))
        groups = {e for e, v in links if (v, RDF.type, S.EventSeries) in obs}
        check(
            recurring == groups and len(recurring) == len(links),
            f"Incomplete series links for {p.id} {list(recurring ^ groups)[:3]}",
        )
        file.parent.mkdir(parents=True, exist_ok=True)
        data = cg.serialize(format="nquads", encoding="utf-8")
        file.write_bytes(gzip.compress(data, compresslevel=2, mtime=0))
        profile = dict(
            persona=p.id,
            seed=p.seed,
            template=p.archetype,
            age=p.age,
            country=p.country_code,
            observed_triples=len(obs),
            recurring=len(recurring),
            series=len({v for _, v in links}),
            trips=len(rows),
            eligible=sum(not r["exclusion"] for r in rows),
            sha256=digest(file),
        )
        info = dict(profile=profile, trips=rows)
        save(stamp, info)
        return info


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def generate(root, workers):
    cfg = replace(
        DEFAULT,
        timeline=dict(DEFAULT.timeline, **DESIGN["settings"]),
        calendar=dict(DEFAULT.calendar, explicit_series=True),
    )
    with strict_offline():
        fac = PersonaFactory(
            seed=DESIGN["persona_seed"],
            locale_config=get_locale("AT"),
            generation_config=cfg,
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
        "Invalid cohort",
    )
    check(
        all(
            p.country_code == "AT" and p.appt_offset_days == 0 and p.age >= 15
            for p in people
        ),
        "Invalid settings",
    )
    path = root / "design.json"
    frozen = dict(
        DESIGN,
        roster=[dict(persona=p.id, template=p.archetype, seed=p.seed) for p in people],
    )
    if path.exists():
        check(read(path) == frozen, "Inconsistent run plan")
    else:
        save(path, frozen)
    print("Fixed roster and design", digest(path), flush=True)
    records = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, rec in enumerate(
            pool.map(build, [(root, p) for p in people], buffersize=2 * workers), 1
        ):
            records.append(rec)
            if i == 1 or i % 10 == 0:
                print(i, "graphs complete", flush=True)
    table(root / "personas.csv", [r["profile"] for r in records])
    table(root / "trips.csv", [t for r in records for t in r["trips"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    generate(args.out, args.workers)
