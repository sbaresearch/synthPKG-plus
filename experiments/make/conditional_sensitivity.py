"""Post hoc duration-only comparison. Fit a border-only adjustment on the same AT rows."""

import argparse
import random
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

from conditional_travel import DESIGN, SEEDS, check, get_locale, read, rows, save
from travel_analysis import interval, sample_metrics


def run(root):
    data = rows(root / "paired-trips.csv")
    check(
        all(t["excluded_before"] == t["excluded_after"] for t in data),
        "Only for matched eligibility",
    )
    eligible = [t for t in data if not t["excluded_before"]]
    at = [t for t in eligible if t["residence"] == "AT"]
    scale = {
        key: round(
            DESIGN["official"][key]
            / mean(
                int(x["before"])
                for x in at
                if (x["country"] == "AT") == (key == "domestic")
            ),
            6,
        )
        for key in ("domestic", "abroad")
    }
    refs = read(root / "references.json")
    result = {
        "fitted_on": "AT",
        "scale": scale,
        "scope": "Post hoc, duration-only. Applied to the same personal trips, no extra PKGs generated.",
    }
    for cc in SEEDS:
        target = refs[cc]["metrics"]["night_gap"]
        raw = [t for t in eligible if t["residence"] == cc]
        people = rows(root / cc / "before/personas.csv")
        missing = sorted(
            set(DESIGN["templates"]) - set(get_locale(cc).archetype_travel_destinations)
        )
        owners = {p["persona"]: [] for p in people}
        for t in raw:
            foreign = t["country"] != cc
            length = max(
                1,
                int(
                    0.5 + int(t["before"]) * scale["abroad" if foreign else "domestic"]
                ),
            )
            end = (date.fromisoformat(t["start"]) + timedelta(days=length)).isoformat()
            check(
                end <= "2025-12-31"
                and not any(
                    x["residence"] == cc
                    and x["persona"] == t["persona"]
                    and t["start"] < x["start"] <= end
                    for x in data
                ),
                "Clipped comparison needed",
            )
            owners[t["persona"]].append((foreign, length, int(t["after"])))
        clusters = [
            [owners[p["persona"]] for p in people if p["template"] == temp]
            for temp in DESIGN["templates"]
        ]

        def compare(pairs):
            base = sample_metrics([(f, n) for f, n, _ in pairs])
            conditional = sample_metrics([(f, n) for f, _, n in pairs])
            if not base or not conditional:
                return None
            return dict(
                border_only=base,
                conditional=conditional,
                extra_error_reduction=abs(base["night_gap"] - target)
                - abs(conditional["night_gap"] - target),
            )

        rng = random.Random(DESIGN["bootstrap_seed"])
        summary = compare([x for person in owners.values() for x in person])
        draws = [
            compare([x for g in clusters for _ in g for x in rng.choice(g)])
            for _ in range(DESIGN["draws"])
        ]
        summary.update(
            extra_error_reduction_ci=interval(
                [d["extra_error_reduction"] for d in draws if d]
            ),
            templates_without_configured_destinations=missing,
            trips_from_these_templates=sum(t["template"] in missing for t in raw),
            foreign_trips_from_these_templates=sum(
                t["template"] in missing and t["country"] != cc for t in raw
            ),
            international_family_visits=sum(
                t["purpose"] == "family" and t["country"] != cc for t in raw
            ),
        )
        result[cc] = summary
        print(
            cc,
            summary["border_only"]["night_gap"],
            summary["extra_error_reduction"],
            summary["extra_error_reduction_ci"],
            flush=True,
        )
    save(root / "sensitivity.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
