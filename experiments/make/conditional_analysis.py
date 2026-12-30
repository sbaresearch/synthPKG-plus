"""Independent references, paired cluster bootstrap, and within-profile randomisation."""

import argparse
import random
from collections import Counter
from pathlib import Path
from statistics import mean

from conditional_travel import (
    ARMS,
    AT,
    DESIGN,
    SEEDS,
    check,
    digest,
    read,
    rows,
    save,
    table,
)
from travel_analysis import interval, sample_metrics, shuffled
from verify_travel import exact

URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{}?lang=en&geo=DE&geo=FR&time=2025"
KEYS = ("night_gap", "abroad_gap_pp")


def cell(data, cc, dest, dur):
    keys = dict(
        freq="A",
        c_dest=dest,
        purpose="PER",
        duration=dur,
        unit="NR",
        geo=cc,
        time="2025",
    )
    i = 0
    check(
        set(keys) == set(data["id"]) and data["source"] == "ESTAT",
        "Unexpected dimensions",
    )
    for axis, size in zip(data["id"], data["size"], strict=True):
        i = i * size + data["dimension"][axis]["category"]["index"][keys[axis]]
    check(
        not data.get("status", {}).get(str(i)),
        f"Flagged Eurostat cell {cc} {dest} {dur}",
    )
    v = data["value"][str(i)]
    check(v > 0, "Missing cell")
    return v


def references(root):
    out = {"AT": dict(source=DESIGN["source"], metrics=DESIGN["official"])}
    for cc in ("DE", "FR"):
        sources = {}
        for name, code in [("trips", "tour_dem_tttot"), ("nights", "tour_dem_tntot")]:
            path = root / "stats" / f"{name}-2025.json"
            data = read(path)
            check(data["label"].lower().startswith(name), "Source file mismatch")
            values = {
                d: {dur: cell(data, cc, d, dur) for dur in ["N_GE1", "N1-3", "N_GE4"]}
                for d in ["DOM", "FOR", "WORLD"]
            }
            for r in values.values():
                check(
                    abs(r["N_GE1"] - r["N1-3"] - r["N_GE4"]) <= 1,
                    "Duration totals disagree",
                )
            for k, v in values["WORLD"].items():
                check(
                    abs(v - values["DOM"][k] - values["FOR"][k]) <= 1,
                    "Destination totals disagree",
                )
            sources[name] = dict(
                source=URL.format(code),
                updated=data["updated"],
                sha256=digest(path),
                values=values,
            )
        t, n = [sources[k]["values"] for k in ("trips", "nights")]
        d, a = [n[k]["N_GE1"] / t[k]["N_GE1"] for k in ("DOM", "FOR")]
        s, l = [100 * t["FOR"][k] / t["WORLD"][k] for k in ("N1-3", "N_GE4")]
        out[cc] = dict(
            sources=sources,
            metrics=dict(
                domestic=d,
                abroad=a,
                night_gap=a - d,
                short_abroad_pct=s,
                long_abroad_pct=l,
                abroad_gap_pp=l - s,
            ),
            foreign_share=100 * t["FOR"]["N_GE1"] / t["WORLD"]["N_GE1"],
        )
    return out


def validate(root, cc):
    people, records = [], []
    for arm in ARMS:
        base = root / cc / arm
        p = rows(base / "personas.csv")
        r = rows(base / "trips.csv")
        check(
            len(p)
            == len(set(x["persona"] for x in p))
            == len(set(x["seed"] for x in p))
            == 120,
            "Invalid roster",
        )
        check(
            Counter(x["template"] for x in p) == {t: 10 for t in DESIGN["templates"]},
            "Profile mix",
        )
        check(all(x["country"] == cc for x in p), "Wrong country")
        for person in p:
            owned = [x for x in r if x["persona"] == person["persona"]]
            check(
                len(owned) == int(person["trips"])
                and all(x["template"] == person["template"] for x in owned)
                and sum(not x["exclusion"] for x in owned) == int(person["eligible"]),
                "Trip counts differ",
            )
        check(
            len({x["trip"] for x in r}) == len(r) == sum(int(x["trips"]) for x in p),
            "Duplicate or missing trip",
        )
        people.append(p)
        records.append(r)
    for a, b in zip(*people, strict=True):
        check(
            all(
                a[k] == b[k] for k in ["seed", "template", "persona", "age", "country"]
            ),
            "Profile changed",
        )
    if cc == "AT":
        for a, b in zip(records[0], rows(AT / "trips.csv"), strict=True):
            check(
                all(a[k] == v for k, v in b.items()), "Archived Austrian trip mismatch"
            )
    changed = []
    for a, b in zip(*records, strict=True):
        check(
            all(
                a[k] == b[k]
                for k in (
                    "trip",
                    "persona",
                    "template",
                    "purpose",
                    "destination",
                    "country",
                    "start",
                    "km",
                )
            ),
            "Trip reassigned",
        )
        if a["purpose"] not in DESIGN["eligible_purposes"]:
            check(a == b, "Other purpose changed")
        changed.append(
            dict(
                residence=cc,
                **{
                    k: a[k]
                    for k in (
                        "persona",
                        "template",
                        "trip",
                        "purpose",
                        "destination",
                        "country",
                        "km",
                        "start",
                    )
                },
                before=int(a["nights"]),
                after=int(b["nights"]),
                change=int(b["nights"]) - int(a["nights"]),
                excluded_before=a["exclusion"],
                excluded_after=b["exclusion"],
            )
        )
    return people, records, changed


def analyse(root, cc, ref):
    people, records, changed = validate(root, cc)
    owners = {p["persona"]: [[], []] for p in people[0]}
    templates = DESIGN["templates"]
    counts = {}
    estimates = []
    shuffles = []
    nulls = {}
    for i, arm in enumerate(ARMS):
        valid = [x for x in records[i] if not x["exclusion"]]
        groups = {t: [] for t in templates}
        for r in valid:
            item = (r["country"] != cc, int(r["nights"]))
            groups[r["template"]].append(item)
            owners[r["persona"]][i].append(item)
        pairs = [v for g in groups.values() for v in g]
        calc = sample_metrics(pairs)
        check(calc is not None, "Insufficient coverage")
        estimates.append(calc)
        a = sum(f for f, n in pairs)
        s = sum(n <= 3 for f, n in pairs)
        sa = sum(n <= 3 and f for f, n in pairs)
        counts[arm] = dict(
            personas=len(people[i]),
            observed_triples=sum(int(x["observed_triples"]) for x in people[i]),
            all_trips=len(records[i]),
            eligible=len(pairs),
            contributors=len({x["persona"] for x in valid}),
            foreign_contributors=len(
                {x["persona"] for x in valid if x["country"] != cc}
            ),
            domestic=len(pairs) - a,
            abroad=a,
            foreign_share=100 * a / len(pairs),
            short=s,
            long=len(pairs) - s,
            short_abroad=sa,
            long_abroad=a - sa,
            exclusions=dict(
                Counter(x["exclusion"] for x in records[i] if x["exclusion"])
            ),
            purposes=dict(Counter(x["purpose"] for x in valid)),
            mixed_templates=sum(
                len({f for f, n in group}) == 2 for group in groups.values()
            ),
            first_start=min(x["start"] for x in valid),
            last_end=max(x["end"] for x in valid),
            by_template={
                t: dict(domestic=sum(not f for f, n in g), abroad=sum(f for f, n in g))
                for t, g in groups.items()
            },
        )
        rng = random.Random(DESIGN["permutation_seed"])
        permuted = [
            sample_metrics(list(shuffled(groups.values(), rng)))
            for _ in range(DESIGN["draws"])
        ]
        shuffles.append(permuted)
        g = list(groups.values())
        nulls[arm] = {
            KEYS[0]: exact(g),
            KEYS[1]: exact([[(f, int(n <= 3)) for f, n in group] for group in g]),
        }
    clusters = [
        [owners[p["persona"]] for p in people[0] if p["template"] == t]
        for t in templates
    ]
    rng = random.Random(DESIGN["bootstrap_seed"])
    samples = []
    for _ in range(DESIGN["draws"]):
        sample = [rng.choice(g) for g in clusters for _ in g]
        pair = [
            sample_metrics([x for person in sample for x in person[j]]) for j in (0, 1)
        ]
        if all(pair):
            samples.append(pair)
    check(len(samples) > 0.95 * DESIGN["draws"], "Too many undefined samples")
    result = []
    for k, target in ref.items():
        b, c = [m[k] for m in estimates]
        stats = dict(
            country=cc,
            measure=k,
            reference=target,
            before=b,
            after=c,
            change=c - b,
            before_absolute_error=abs(b - target),
            after_absolute_error=abs(c - target),
            error_reduction=abs(b - target) - abs(c - target),
        )
        for label, seq in [
            ("change", [z[k] - x[k] for x, z in samples]),
            (
                "error_reduction",
                [abs(x[k] - target) - abs(z[k] - target) for x, z in samples],
            ),
        ]:
            stats[label + "_low"], stats[label + "_high"] = interval(seq)
        for i, arm in enumerate(ARMS):
            null = [m[k] for m in shuffles[i]]
            stats[arm + "_low"], stats[arm + "_high"] = interval(
                [x[i][k] for x in samples]
            )
            stats[arm + "_shuffle"] = mean(null)
            stats[arm + "_shuffle_low"], stats[arm + "_shuffle_high"] = interval(null)
            stats[arm + "_shuffle_absolute_error"] = abs(mean(null) - target)
            stats[arm + "_exact_permutation_p"] = (
                nulls[arm][k]["two_sided_p"] if k in KEYS else ""
            )
        result.append(stats)
    matched = [
        x for x in changed if not x["excluded_before"] and not x["excluded_after"]
    ]

    def metrics(subset):
        return {
            arm: sample_metrics([(x["country"] != cc, x[arm]) for x in subset])
            for arm in ARMS
        }

    details = dict(
        counts=counts,
        paired_bootstrap_draws=len(samples),
        exact=nulls,
        common_eligible=len(matched),
        eligibility_change=sum(
            x["excluded_before"] != x["excluded_after"] for x in changed
        ),
        changed=sum(x["change"] != 0 for x in matched),
        shortened=sum(x["change"] < 0 for x in matched),
        lengthened=sum(x["change"] > 0 for x in matched),
        people_changed=len({x["persona"] for x in matched if x["change"]}),
        common=metrics(matched),
        leisure_only=metrics([x for x in matched if x["purpose"] == "leisure"]),
        by_template_omitted={
            t: metrics([x for x in matched if x["template"] != t]) for t in templates
        },
    )
    return result, details, changed


def run(root, countries):
    refs = references(root)
    check(read(root / "freeze.json")["seeds"] == SEEDS, "Changed seed plan")
    save(root / "references.json", refs)
    estimates, profiles, details, changes = [], set(), {}, []
    for cc in countries:
        seeds = {x["seed"] for x in rows(root / cc / "before/personas.csv")}
        check(not profiles.intersection(seeds), "Overlapping cohorts")
        profiles.update(seeds)
        result, details[cc], trips = analyse(root, cc, refs[cc]["metrics"])
        estimates.extend(result)
        changes.extend(trips)
        print(
            cc,
            details[cc]["common_eligible"],
            "paired eligible trips,",
            details[cc]["changed"],
            "changed",
            flush=True,
        )
        for r in result:
            print(
                r["measure"],
                *(
                    round(r[k], 3)
                    for k in (
                        "reference",
                        "before",
                        "after",
                        "before_shuffle",
                        "after_shuffle",
                        "error_reduction",
                        "error_reduction_low",
                        "error_reduction_high",
                    )
                ),
                flush=True,
            )
    table(root / "comparison.csv", estimates)
    table(root / "paired-trips.csv", changes)
    save(root / "diagnostics.json", details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("countries", nargs="*")
    args = parser.parse_args()
    run(args.out, args.countries or list(SEEDS))
