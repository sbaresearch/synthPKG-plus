"""Check the travel extract against saved N-Quads, and the Monte Carlo baseline by enumeration."""

import argparse
import gzip
from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction
from math import comb
from pathlib import Path

from journal.common import save
from rdflib import RDF, Dataset
from travel_analysis import design_check, sample_metrics
from travel_realism import NAMED_GRAPHS, PKG, check, digest, unique


def exact(groups):
    # Under a within-template shuffle, every subset of k trip lengths is equally likely
    # to occupy the k international rows in that template. Count each allocation once.
    hist = Counter({0: 1})
    ways = 1
    observed = 0
    for group in groups:
        k = sum(int(abroad) for abroad, n in group)
        observed += sum(n for abroad, n in group if abroad)
        ways *= comb(len(group), k)
        weights = [Counter() for _ in range(k + 1)]
        weights[0][0] = 1
        for _, n in group:
            for j in range(k, 0, -1):
                for v, m in weights[j - 1].items():
                    weights[j][v + n] += m
        tmp = Counter()
        for v, m in hist.items():
            for n, c in weights[k].items():
                tmp[v + n] += m * c
        hist = tmp
    check(
        sum(hist.values()) == ways and hist[observed] > 0, "Exact distribution mismatch"
    )
    centre = Fraction(sum(v * m for v, m in hist.items()), ways)
    return dict(
        allocations=ways,
        observed_sum=observed,
        expected_sum=float(centre),
        two_sided_p=sum(
            m for v, m in hist.items() if abs(v - centre) >= abs(observed - centre)
        )
        / ways,
    )


def verify(root, dest):
    people, rows = design_check(root)
    idx = {r["trip"]: r for r in rows}
    verified = set()
    for person in people:
        f = root / "graphs" / (person["persona"] + ".nq.gz")
        check(digest(f) == person["sha256"], "Graph checksum mismatch")
        with gzip.open(f, "rb") as stream:
            # Filter to just trip subjects and incoming hasTrip assertions before RDF parsing.
            data = b"".join(
                line
                for line in stream
                if b"_trip_" in line.split(b" ", 1)[0] or b"/hasTrip>" in line
            )
        if not data:
            check(int(person["trips"]) == 0, "Missing travel block")
            continue
        ds = Dataset()
        ds.parse(data=data, format="nquads")
        g = ds.graph(NAMED_GRAPHS["observed_pkg"])
        trips = set(g.objects(None, PKG.hasTrip))
        check(len(trips) == int(person["trips"]), "Trip count mismatch")
        for t in trips:
            r = idx[str(t)]
            check(
                str(t) not in verified
                and person["persona"] == r["persona"]
                and (t, RDF.type, PKG.Trip) in g,
                "Invalid identity",
            )
            check(
                unique(g, t, PKG.travelPurpose) == r["purpose"]
                and unique(g, t, PKG.destination) == r["destination"],
                "Purpose or destination differs",
            )
            start = unique(g, t, PKG.travelDeparture)
            end = unique(g, t, PKG.travelReturn)
            check(
                start == r["start"]
                and end == r["end"]
                and (date.fromisoformat(end) - date.fromisoformat(start)).days
                == int(r["nights"]),
                "Night count mismatch",
            )
            if not r["exclusion"]:
                check(
                    (r["country"] == "AT") == r["destination"].endswith(", Austria"),
                    "Destination country differs",
                )
            verified.add(str(t))
    check(verified == set(idx), "Missing trip")
    groups = defaultdict(list)
    for r in rows:
        if not r["exclusion"]:
            groups[r["template"]].append((r["country"] != "AT", int(r["nights"])))
    short = [[(flag, int(n <= 3)) for flag, n in g] for g in groups.values()]
    eligible = [r for r in rows if not r["exclusion"]]
    result = dict(
        graphs=len(people),
        verified_trips=len(verified),
        min_departure=min(r["start"] for r in eligible),
        latest_return=max(r["end"] for r in eligible),
        nights=exact(groups.values()),
        short_trips=exact(short),
        leisure_only_diagnostic=sample_metrics(
            [
                (r["country"] != "AT", int(r["nights"]))
                for r in eligible
                if r["purpose"] == "leisure"
            ]
        ),
        family_abroad=sum(
            r["country"] != "AT" and r["purpose"] == "family" for r in eligible
        ),
    )
    print(result)
    save(dest / "verification.json", result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    verify(args.root, args.dest)
