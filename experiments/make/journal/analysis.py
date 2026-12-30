"""Blind sampling and conservative graph-level inference."""

import csv
import json
import random
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import mean

from .common import read, save, table
from .planning import START, day


def ordinal_alpha(pairs):
    """Two complete raters per included unit. Ordinal distance uses pooled midranks."""
    ratings = [v for p in pairs for v in p]
    counts = Counter(ratings)
    if len(counts) < 2:
        return None
    rank = {
        k: sum(n for v, n in counts.items() if v < k) + count / 2
        for k, count in counts.items()
    }
    distance = lambda a, b: (rank[a] - rank[b]) ** 2
    observed = mean(distance(a, b) for a, b in pairs)
    expected = sum(
        n * m * distance(a, b) for a, n in counts.items() for b, m in counts.items()
    ) / (len(ratings) * (len(ratings) - 1))
    return 1 - observed / expected


def review(out):
    groups = defaultdict(list)
    flags = []
    for f in sorted(out.glob("*/complete.json")):
        meta = read(f)
        if not (f.parent / "revised").is_dir():
            continue
        groups[meta["profile"], meta["arm"]].append(f.parent)
        scores = read(f.parent / "initial/scores.json")
        flags.extend((f.parent, k) for k, v in scores["ledger"].items() if v == "flag")
    if not groups:
        raise ValueError("Run a matched experiment first")
    rng = random.Random(4377)
    key, packets = {}, []

    def packet(root, when, sample):
        plan = read(root / "profile.json")
        last = day(plan["end"]) - timedelta(days=2)
        start = max(START, min(when, last))
        pair = []
        for version in ("initial", "revised"):
            code = "H" + str(rng.randrange(100000000, 1000000000))
            rows = read(root / version / "records.json")
            visible = [
                x
                for x in rows
                if day(x["start"]) <= start + timedelta(days=2)
                and day(x.get("end", x["start"])) >= start
            ]
            focus = {r["id"] for r in visible}
            anchors = focus | {r["about"] for r in visible if "about" in r}
            visible = [
                r for r in rows if r["id"] in anchors or r.get("about") in anchors
            ]
            visible.sort(key=lambda x: (x["start"], x["text"]))
            codes = {r["id"]: f"R{i}" for i, r in enumerate(visible, 1)}
            key[code] = dict(
                history=root.name,
                version=version,
                sample=sample,
                date=str(start),
                evidence={f"R{i}": r["id"] for i, r in enumerate(visible, 1)},
            )
            view = [
                dict(
                    record=f"R{i}",
                    context_only=r["id"] not in focus,
                    refers_to=codes.get(r.get("about")),
                    **{k: v for k, v in r.items() if k not in ("id", "about")},
                )
                for i, r in enumerate(visible, 1)
            ]
            pair.append(
                dict(
                    case=code,
                    date=str(start),
                    profile={
                        k: plan[k]
                        for k in (
                            "job",
                            "city",
                            "age",
                            "work_mode",
                            "weekly_hours",
                            "contacts",
                        )
                    },
                    records=view,
                )
            )
        packets.append(pair)

    for group, roots in groups.items():
        rng.shuffle(roots)
        for root in roots[:3]:
            n = (day(read(root / "profile.json")["end"]) - START).days
            original = read(root / "initial/records.json")
            starts = [START + timedelta(days=i) for i in range(n - 1)]
            eligible = [
                t
                for t in starts
                if any(t <= day(r["start"]) <= t + timedelta(days=2) for r in original)
            ]
            if eligible:
                packet(root, rng.choice(eligible), "random")
        changed = 0
        for root in roots[3:] + roots[:3]:
            a = {r["id"]: r for r in read(root / "initial/records.json")}
            b = {r["id"]: r for r in read(root / "revised/records.json")}
            edits = [a[k] for k in a if a[k] != b.get(k)]
            if edits:
                packet(
                    root, day(rng.choice(edits)["start"]) - timedelta(days=1), "edit"
                )
                changed += 1
                if changed == 2:
                    break
    save(out / "private-key.json", key)
    for who in "AB":
        rng.shuffle(packets)
        for pair in packets:
            rng.shuffle(pair)
        cases = [p[i] for i in [0, 1] for p in packets]
        save(out / f"sequences-{who}.json", cases)
        table(
            out / f"ratings-{who}.csv",
            [
                dict(case=x["case"], plausibility="", evidence="", reason="", guess="")
                for x in cases
            ],
        )
    examples = []
    for rid, (root, k) in enumerate(rng.sample(flags, min(30, len(flags))), 1):
        report = read(root / "initial/scores.json")
        ids = k.split("|")[1:] + report.get("detail", {}).get(k, [])
        profile = read(root / "profile.json")
        context = read(root / "initial/records.json")
        context.extend(r for r in read(root / "schedule.json") if r["kind"] == "health")
        visit_scope = {}
        if k.startswith("visit_link|"):
            meeting = next(r for r in context if r["id"] == ids[0])
            visit_scope = {
                "visit_scope": "All visits on the meeting date plus all visits linked to that meeting on any date.",
                "visits": [
                    {
                        "start": v["start"],
                        "end": v.get("end"),
                        "place": v["place"],
                        "linked_to": "this meeting"
                        if v.get("about") == meeting["id"]
                        else "another record"
                        if v.get("about")
                        else "no explicit link",
                    }
                    for v in context
                    if v["kind"] == "visit"
                    and (
                        v["start"][:10] == meeting["start"][:10]
                        or v.get("about") == meeting["id"]
                    )
                ],
            }
        examples.append(
            dict(
                case=rid,
                **visit_scope,
                rule=k.split("|")[0],
                records=[
                    {t: v for t, v in r.items() if t not in ("id", "about")}
                    for r in context
                    if r["id"] in ids
                ],
                assumptions={
                    x: profile[x]
                    for x in (
                        "opening_hours",
                        "weekly_hours_by_site",
                        "holiday_hours",
                        "contacts",
                        "series",
                        "min_transfer_minutes",
                    )
                    if x in profile
                },
            )
        )
    save(out / "flags.json", examples)
    for who in "AB":
        table(
            out / f"flags-{who}.csv",
            [dict(case=x["case"], confirmed="", reason="") for x in examples],
            ["case", "confirmed", "reason"],
        )


def ratings(out, files):
    key = read(out / "private-key.json")
    if files[0].samefile(files[1]):
        raise ValueError("Use independent raters")
    reviews = []
    results = []
    for path in files:
        answers = {}
        tally = Counter()
        groups = defaultdict(dict)
        for row in csv.DictReader(path.open()):
            case = row["case"]
            value = row["plausibility"]
            if case in answers or value not in ["1", "2", "3", "4", "5", "NA"]:
                raise ValueError("Duplicate or missing rating")
            meta = key[case]
            if not row["reason"] or (
                value != "NA"
                and (
                    not row["evidence"]
                    or set(row["evidence"].split()) - set(meta["evidence"])
                )
            ):
                raise ValueError("Give reasons and cite the displayed evidence")
            answers[case] = int(value) if value != "NA" else None
            if row["guess"] in ["S", "P", "S+c", "P+c"]:
                arm = read(out / meta["history"] / "complete.json")["arm"]
                tally["guesses"] += 1
                tally["correct"] += int(
                    row["guess"] == arm + ("+c" if meta["version"] == "revised" else "")
                )
            groups[meta["sample"], meta["history"]][meta["version"]] = answers[case]
        if set(answers) != set(key):
            raise ValueError("Missing cases")
        for (sample, history), pair in groups.items():
            a, b = pair["initial"], pair["revised"]
            outcome = (
                "unknown"
                if None in [a, b]
                else "improved"
                if b > a
                else "worse"
                if a > b
                else "tied"
            )
            tally[sample + "_" + outcome] += 1
        results.append(tally)
        reviews.append(answers)
    pairs = [
        (reviews[0][k], reviews[1][k]) for k in key if reviews[0][k] and reviews[1][k]
    ]
    return dict(by_rater=results, ordinal_alpha=ordinal_alpha(pairs), pairs=len(pairs))


def estimates(cells, iterations=10000, permutation=False):
    """Cells map (profile, planner) to original/revision pairs. Never pool records."""
    rng = random.Random(7234)
    profiles = sorted({k[0] for k in cells})

    def contrasts(c):
        return [
            100
            * mean(
                mean(a for a, b in c[p, "S"]) - mean(a for a, b in c[p, "P"])
                for p in profiles
            ),
            *[
                100 * mean(mean(b - a for a, b in c[p, m]) for p in profiles)
                for m in ["P", "S"]
            ],
        ]

    observed = contrasts(cells)
    boot = [[], [], []]
    extreme = [0, 0]
    for _ in range(iterations):
        sample = {k: rng.choices(c, k=len(c)) for k, c in cells.items()}
        for draws, x in zip(boot, contrasts(sample)):
            draws.append(x)
        if permutation:
            mixed = {}
            for p in profiles:
                pool = cells[p, "S"] + cells[p, "P"]
                rng.shuffle(pool)
                n = len(cells[p, "S"])
                mixed[p, "S"], mixed[p, "P"] = pool[:n], pool[n:]
            swap = {
                k: [(b, a) if rng.random() < 0.5 else (a, b) for a, b in c]
                for k, c in cells.items()
            }
            for i, z in enumerate([contrasts(mixed)[0], contrasts(swap)[1]]):
                extreme[i] += int(abs(z) >= abs(observed[i]))
    result = {}
    labels = ["S_minus_P", "P_change", "S_change"]
    for label, draws, x in zip(labels, boot, observed):
        draws.sort()
        result[label] = dict(
            pp=x, ci95=[draws[int((iterations - 1) * q)] for q in [0.025, 0.975]]
        )
    if permutation:
        raw = [(x + 1) / (iterations + 1) for x in extreme]
        i, j = sorted(range(2), key=raw.__getitem__)
        result[labels[i]]["holm"] = min(1, 2 * raw[i])
        result[labels[j]]["holm"] = min(1, max(2 * raw[i], raw[j]))
    return result


def analyse(out, reviewers=None):
    spec = read(out / "design.json")
    complete = list(sorted(out.glob("*/complete.json")))
    summary = dict(
        completed=len(complete),
        planned=2 * len(spec["profiles"]) * spec["runs"],
        mode=spec["mode"],
    )
    counts = defaultdict(Counter)
    minimum = {}
    from .behaviour import eligibility

    diagnostics = defaultdict(list)
    signatures = set()
    for f in complete:
        root = f.parent
        meta = read(f)
        for file in sorted(root.glob("*/scores.json")):
            score = read(file)
            group = meta["profile"] + " " + meta["arm"] + " " + file.parent.name
            diagnostics[root.name].append((file.parent.name, meta, score["rules"]))
            count = counts[group]
            count.update(
                graphs=1,
                shacl=len(score["shacl"]),
                complete_meetings=int(score["evidence"]["meeting_ok"]),
                complete_trips=int(score["evidence"]["trip_ok"]),
                records=sum(score["records"].values()),
            )
            count["histories_with_away_flag"] += int(
                score["rules"]["away"].get("flag", 0) > 0
            )
            for rule, data in score["rules"].items():
                n = data.get("pass", 0) + data.get("flag", 0)
                minimum[rule] = min(minimum.get(rule, n), n)
                for k, v in data.items():
                    count[rule + "_" + k] += v
        if (root / "paired.json").exists():
            pair = read(root / "paired.json")
            d = counts[meta["profile"] + " " + meta["arm"] + " changes"]
            for field in (
                "repaired",
                "new_conflicts",
                "lost",
                "new_flags",
                "lost_flags",
            ):
                d[field] += len(pair[field])
            d.update(
                repair_denominator=pair["repair_denominator"],
                new_denominator=pair["new_denominator"],
                lost_evidence=sum(map(len, pair["lost_evidence"].values())),
            )
        if (root / "usage.jsonl").exists():
            for line in (root / "usage.jsonl").read_text().splitlines():
                rec = json.loads(line)
                if rec["key"] in signatures:
                    continue
                signatures.add(rec["key"])
                counts["model " + rec["model"]].update(
                    calls=1,
                    cache_reads=int(rec["cached"]),
                    seconds=rec["seconds"],
                    **{
                        k: v
                        for k, v in rec["usage"].items()
                        if k in ("input_tokens", "output_tokens")
                    },
                )
    # Freeze eligible screens on separate development data before a full run.
    # No inclusion or exclusion may depend on the observed effect direction.
    # Protocol 4 reconciles nested trips during generation. The trip-overlap
    # diagnostic can no longer be independent of that scheduling policy.
    guarded = spec.get("protocol") == 4
    gate = eligibility(minimum, [] if guarded else None)
    summary.update(
        groups=counts,
        minimum_assessable=minimum,
        coverage=gate,
        inference=None,
        reason="Insufficient independent measures or no frozen development selection.",
    )
    registry = out / "development-rules.json"
    if registry.exists() and spec.get("protocol") in (2, 3, 4):
        frozen = read(registry)
        if (
            not frozen.get("source")
            or not frozen.get("justification")
            or frozen.get("source") == out.name
        ):
            raise ValueError("A separate documented development sample is required")
        rules = sorted(set(frozen["independent"]))
        if guarded and "trip_overlap" in rules:
            raise ValueError("Trip overlap is a generation diagnostic in protocol 4")
        gate = eligibility(frozen["minimum_assessable"], rules)
        summary["development_coverage"] = gate
        selected = gate["qualifying"]
        if any(k not in minimum for k in selected):
            raise ValueError("Unknown frozen rule")
        if (
            gate["eligible"]
            and spec["mode"] == "matched"
            and len(complete) == summary["planned"]
            and spec["runs"] >= 2
            and all(minimum[k] > 0 for k in selected)
        ):
            cells = defaultdict(list)
            for history, reports in diagnostics.items():
                scores = {}
                for version, meta, led in reports:
                    if version not in ("initial", "revised"):
                        continue
                    scores[version] = mean(
                        led[k].get("flag", 0)
                        / (led[k].get("flag", 0) + led[k].get("pass", 0))
                        for k in selected
                    )
                cells[meta["profile"], meta["arm"]].append(
                    (scores["initial"], scores["revised"])
                )
            summary.update(inference=estimates(cells), reason=None)
    if reviewers:
        summary["human"] = ratings(out, reviewers)
    save(out / "analysis.json", summary)
    print(summary)


def calendar_scores(out, files):
    key = {
        x["case"]: x["history"]
        for x in csv.DictReader((out / "coordinator-key.csv").open())
    }
    a, b = [read(f) for f in files]
    if a["rater"] == b["rater"]:
        raise ValueError("Two independent calendar reviews required")
    result = {}
    for metric in ("feasible", "plausible"):
        pairs = []
        hist = defaultdict(Counter)
        for review in (a, b):
            scores = {r["case"]: r[metric] for r in review["ratings"]}
            if (
                set(scores) != set(key)
                or len(review["ratings"]) != len(key)
                or set(scores.values()) - {"1", "2", "3", "4", "5", "NA"}
            ):
                raise ValueError("Check calendar coverage")
            for k, v in scores.items():
                hist[key[k].rstrip("123")][v] += 1
            pairs.append(scores)
        usable = [
            (int(pairs[0][k]), int(pairs[1][k]))
            for k in key
            if "NA" not in [r[k] for r in pairs]
        ]
        result[metric] = dict(
            alpha=ordinal_alpha(usable), paired_cases=len(usable), ratings=hist
        )
    save(out / "calendar-scores.json", result)


def flags(out, files):
    cases = {str(r["case"]) for r in read(out / "flags.json")}
    if files[0].samefile(files[1]):
        raise ValueError("Two separate forms required")
    results = []
    for f in files:
        rows = list(csv.DictReader(f.open()))
        if {r["case"] for r in rows} != cases or len(rows) != len(cases):
            raise ValueError("Missing or duplicated flag review")
        counter = Counter(r["confirmed"] for r in rows)
        if set(counter) - {"yes", "no", "NA"}:
            raise ValueError("Use yes, no or NA")
        n = counter["yes"] + counter["no"]
        results.append(
            dict(counts=counter, precision=counter["yes"] / n if n else None)
        )
    save(out / "flag-scores.json", results)
