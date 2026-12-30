"""Verify the travel extracts and connected calendar, lodging and finance records in saved N-Quads."""

import argparse
import gzip
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path

from conditional_travel import ARMS, SEEDS, check, digest, read, rows, save
from privpkg.geo.gazetteer import lookup
from rdflib import RDF, Dataset, URIRef
from travel_realism import NAMED_GRAPHS, PKG, S, unique


def audit(job):
    file, profile, raw = job
    check(digest(file) == profile["sha256"], "Changed graph")
    with gzip.open(file, "rb") as f:
        data = b"\n".join(
            line
            for line in f.read().splitlines()
            if b"_trip_" in line or b"/hasTrip>" in line or b"_booking_hotel_" in line
        )
    ds = Dataset()
    if data:
        ds.parse(data=data, format="nquads")
    g = ds.graph(NAMED_GRAPHS["observed_pkg"])
    nodes = set(g.objects(None, PKG.hasTrip))
    check(
        nodes
        == set(g.subjects(RDF.type, PKG.Trip))
        == {URIRef(x["trip"]) for x in raw},
        "Trip list mismatch",
    )
    counts = Counter(graphs=1, trips=len(nodes))
    for t in raw:
        node = URIRef(t["trip"])
        check(
            unique(g, node, PKG.destination) == t["destination"]
            and unique(g, node, PKG.travelPurpose) == t["purpose"],
            "Trip fields",
        )
        if not t["exclusion"]:
            check(lookup(t["destination"]).cc == t["country"], "Country")
            counts["eligible"] += 1
        check(
            (date.fromisoformat(t["end"]) - date.fromisoformat(t["start"])).days
            == int(t["nights"]),
            "Length",
        )
        cal = URIRef(str(node) + "_cal")
        check(
            (cal, RDF.type, S.Event) in g and (None, PKG.hasEvent, cal) in g,
            "Missing calendar event",
        )
        lodging = [
            b
            for b in g.objects(node, PKG.hasBooking)
            if (b, RDF.type, S.LodgingReservation) in g
        ]
        for field, p, travel in [
            ("start", S.startDate, PKG.travelDeparture),
            ("end", S.endDate, PKG.travelReturn),
        ]:
            check(
                t[field]
                == unique(g, node, p)
                == unique(g, node, travel)
                == unique(g, cal, p)[:10],
                "Travel or calendar dates",
            )
            for book in lodging:
                check(unique(g, book, p) == t[field], "Lodging date")
        counts["calendar"] += 1
        tx = [
            x
            for x in g.subjects(PKG.bookingForTrip, node)
            if "_booking_hotel_" in str(x)
        ]
        if t["purpose"] == "medical" and lodging and not tx:
            # Medical slots are separate from regular trips in the finance projection.
            counts["medical_lodging_without_charge"] += 1
            continue
        check(len(tx) == len(lodging) <= 1, f"Hotel charge count differs for {node}")
        if lodging:
            check(
                Decimal(unique(g, lodging[0], S.price))
                == Decimal(unique(g, tx[0], S.price)),
                "Charge mismatch",
            )
            check(
                "(" + t["nights"] + " nights)" in unique(g, tx[0], S.name),
                "Duration in charge text",
            )
            counts["lodging_and_charge"] += 1
    return counts


def run(root, workers, countries):
    lock = digest(root / "freeze.json")
    summary = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for cc in countries:
            for arm in ARMS:
                base = root / cc / arm
                people = rows(base / "personas.csv")
                trips = rows(base / "trips.csv")
                jobs = []
                for p in people:
                    stamp = read(base / "entries" / (p["persona"] + ".json"))
                    check(
                        stamp["lock"] == lock
                        and stamp["profile"]["sha256"] == p["sha256"],
                        "Run mismatch",
                    )
                    jobs.append(
                        (
                            base / "graphs" / (p["persona"] + ".nq.gz"),
                            p,
                            [r for r in trips if r["persona"] == p["persona"]],
                        )
                    )
                total = sum(pool.map(audit, jobs), Counter())
                check(
                    total["graphs"] == 120 and total["trips"] == len(trips),
                    "Missing graph or row",
                )
                summary[cc + "_" + arm] = dict(total)
                print(cc, arm, total, flush=True)
    save(root / "graph-audit.json", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("countries", nargs="*")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    run(args.out, args.workers, args.countries or list(SEEDS))
