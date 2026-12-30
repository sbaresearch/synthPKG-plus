"""Trip-level comparison, template-conditioned permutation control, persona bootstrap."""

import argparse
import csv
import random
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

from journal.common import read, save, table
from travel_realism import DESIGN, check


def sample_metrics(trips):
    domestic = [n for foreign, n in trips if not foreign]
    abroad = [n for foreign, n in trips if foreign]
    short = [foreign for foreign, n in trips if n <= 3]
    long = [foreign for foreign, n in trips if n >= 4]
    if not all((domestic, abroad, short, long)):
        return None
    d, a = sum(domestic) / len(domestic), sum(abroad) / len(abroad)
    s, l = 100 * sum(short) / len(short), 100 * sum(long) / len(long)
    return dict(
        domestic=d,
        abroad=a,
        night_gap=a - d,
        short_abroad_pct=s,
        long_abroad_pct=l,
        abroad_gap_pp=l - s,
    )


def shuffled(groups, rng):
    for trips in groups:
        nights = [n for _, n in trips]
        rng.shuffle(nights)
        yield from ((t[0], n) for t, n in zip(trips, nights, strict=True))


def resample(groups, rng):
    for people in groups:
        for _ in people:
            yield from rng.choice(people)


def interval(values):
    seq = sorted(values)

    def quantile(p):
        loc = (len(seq) - 1) * p
        i = int(loc)
        return seq[i] + (loc - i) * (seq[min(i + 1, len(seq) - 1)] - seq[i])

    return [quantile(0.025), quantile(0.975)]


def design_check(root):
    design = read(root / "design.json")
    roster = design.pop("roster")
    check(design == DESIGN, "Analysis differs from locked design")

    def rows(name):
        with (root / name).open(newline="") as s:
            return list(csv.DictReader(s))

    people = rows("personas.csv")
    raw = rows("trips.csv")
    check(
        len(people) == 120
        and [(r["persona"], r["template"], int(r["seed"])) for r in people]
        == [(r["persona"], r["template"], r["seed"]) for r in roster],
        "Cohort mismatch",
    )
    check(all(r["country"] == "AT" for r in people), "Non-Austrian persona")
    check(len(set(r["trip"] for r in raw)) == len(raw), "Duplicate trip")
    profile = {r["persona"]: r["template"] for r in people}
    check(
        len(profile) == 120 and set(Counter(profile.values()).values()) == {10},
        "Unbalanced templates",
    )
    for r in raw:
        check(profile[r["persona"]] == r["template"], "Wrong profile")
        if not r["exclusion"]:
            start, end = map(date.fromisoformat, (r["start"], r["end"]))
            check(
                start.year == end.year == 2025
                and (end - start).days == int(r["nights"]) > 0
                and r["country"]
                and r["purpose"] in DESIGN["eligible_purposes"],
                "Ineligible row",
            )
    check(
        Counter(r["persona"] for r in raw)
        == Counter({r["persona"]: int(r["trips"]) for r in people}),
        "Missing trips",
    )
    return people, raw


def compare(root, dest):
    people, raw = design_check(root)
    cases = [r for r in raw if not r["exclusion"]]
    groups = {t: [] for t in DESIGN["templates"]}
    owners = defaultdict(list)
    by_owner = {r["persona"]: [] for r in people}
    for r in cases:
        item = (r["country"] != "AT", int(r["nights"]))
        groups[r["template"]].append(item)
        by_owner[r["persona"]].append(item)
    for r in people:
        cluster = by_owner[r["persona"]]
        check(len(cluster) == int(r["eligible"]), "Eligible count mismatch")
        owners[r["template"]].append(cluster)
    all_trips = [item for group in groups.values() for item in group]
    observed = sample_metrics(all_trips)
    check(observed is not None, "No support for key comparisons")
    perm = random.Random(DESIGN["permutation_seed"])
    boot = random.Random(DESIGN["bootstrap_seed"])
    null = [
        sample_metrics(list(shuffled(groups.values(), perm)))
        for _ in range(DESIGN["draws"])
    ]
    resampled = [
        sample_metrics(list(resample(owners.values(), boot)))
        for _ in range(DESIGN["draws"])
    ]
    valid = [r for r in resampled if r is not None]
    # Exact expected foreign nights and foreign short trips under the conditional shuffle.
    exp_nights = exp_short = 0
    for g in groups.values():
        if not g:
            continue
        fraction = sum(f for f, n in g) / len(g)
        exp_nights += sum(n for f, n in g) * fraction
        exp_short += sum(n <= 3 for f, n in g) * fraction
    a = sum(f for f, n in all_trips)
    s = sum(n <= 3 for f, n in all_trips)
    total = len(all_trips)
    exact = dict(
        domestic=(sum(n for _, n in all_trips) - exp_nights) / (total - a),
        abroad=exp_nights / a,
        short_abroad_pct=100 * exp_short / s,
        long_abroad_pct=100 * (a - exp_short) / (total - s),
    )
    exact.update(
        night_gap=exact["abroad"] - exact["domestic"],
        abroad_gap_pp=exact["long_abroad_pct"] - exact["short_abroad_pct"],
    )
    results = []
    for k, value in observed.items():
        ref = DESIGN["official"][k]
        x = [r[k] for r in null]
        estimate = mean(x)
        ci = interval([r[k] for r in valid])
        low, high = interval(x)
        tail = (
            1 + sum(abs(v - exact[k]) >= abs(value - exact[k]) - 1e-10 for v in x)
        ) / (1 + len(x))
        results.append(
            dict(
                measure=k,
                official=ref,
                observed=value,
                bootstrap_low=ci[0],
                bootstrap_high=ci[1],
                null_mean=estimate,
                null_expected=exact[k],
                null_low=low,
                null_high=high,
                difference_from_official=value - ref,
                absolute_error=abs(value - ref),
                null_absolute_error=abs(estimate - ref),
                difference_from_null=value - estimate,
                permutation_p=tail if k in ["night_gap", "abroad_gap_pp"] else "",
            )
        )

    def subtotal(t, series, clusters):
        return dict(
            template=t,
            people=len(clusters),
            travellers=sum(bool(x) for x in clusters),
            trips=len(series),
            domestic_short=series_count(series, False, True),
            domestic_long=series_count(series, False, False),
            abroad_short=series_count(series, True, True),
            abroad_long=series_count(series, True, False),
            domestic_nights=sum(n for f, n in series if not f),
            abroad_nights=sum(n for f, n in series if f),
            recurring_linked=sum(
                int(r["recurring"]) for r in people if t in ("all", r["template"])
            ),
        )

    pivot = [subtotal(t, g, owners[t]) for t, g in groups.items()]
    pivot.append(subtotal("all", all_trips, list(by_owner.values())))
    exclusions = Counter(r["exclusion"] for r in raw if r["exclusion"])
    overview = dict(
        people=len(people),
        all_trips=len(raw),
        excluded=exclusions,
        eligible=total,
        participants=sum(bool(x) for x in by_owner.values()),
        eligible_domestic=total - a,
        eligible_abroad=a,
        short=s,
        long=total - s,
        eligible_purposes=Counter(r["purpose"] for r in cases),
        bootstrap_draws=len(valid),
        discarded_bootstrap=len(resampled) - len(valid),
        permutations=len(null),
        mixed_templates=sum(len({f for f, n in g}) > 1 for g in groups.values()),
        observed_triples=sum(int(r["observed_triples"]) for r in people),
        series=sum(int(r["series"]) for r in people),
        series_events=pivot[-1]["recurring_linked"],
    )
    table(dest / "comparison.csv", results)
    table(dest / "by-template.csv", pivot)
    save(dest / "counts.json", overview)
    print(overview)
    for r in results:
        print(
            r["measure"],
            *(
                f"{v:.4f}"
                for v in (
                    r["observed"],
                    r["bootstrap_low"],
                    r["bootstrap_high"],
                    r["null_mean"],
                    r["null_low"],
                    r["null_high"],
                )
            ),
            r["permutation_p"],
        )
    return results


def series_count(series, foreign, short):
    return sum(f == foreign and (n <= 3) == short for f, n in series)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    compare(args.root, args.dest)
