"""Descriptive audit of the frozen MAKE comparison, e2b9209. Run from repository root.
python make-study/paired_audit.py runs/confirmation-replay runs/corrected OUT
Supply the results of replay_confirmation.py and revalidate_rdf.py as the first two arguments.
Uses the original parser and cross-checks the corrected RDF and existing score ledgers.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from journal.behaviour import stated_day, stated_time
from rdflib import RDF, Dataset, Namespace

base = Path(__file__).resolve().parent / "results"
schema = Namespace("https://schema.org/")
sp = Namespace("https://w3id.org/synthpkg/")


def read(path):
    return json.loads(path.read_text())


def csvrows(p):
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(out, name, rows):
    with (out / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def indexed(p):
    return {r["id"]: r for r in read(p)}


def rid(u):
    return str(u).rsplit("/", 1)[1]


def graph(p):
    ds = Dataset()
    ds.parse(p, format="nquads")
    return ds.graph(sp["graph/observed_pkg"])


def audit(old, export, out):
    out.mkdir(parents=True, exist_ok=True)
    texts = csvrows(base / "confirmation-diagnostics/texts.csv")
    diagnostics = {(r["history"], r["id"]): r for r in texts if r["kind"] == "message"}
    trips = []
    byhist = []
    stages = []
    all_messages = []
    for h in sorted((old / "confirmation").glob("*_[SP]_01")):
        who = h.name
        profile, planner, _ = who.rsplit("_", 2)
        init = indexed(h / "initial/records.json")
        revised = indexed(h / "revised/records.json")
        draft = indexed(h / "schedule.json")
        writer = indexed(h / "writer.json")
        g = graph(export / who / "initial/dataset.nq")
        updated = graph(export / who / "revised/dataset.nq")
        ledger = read(export / who / "initial/scores.json")["ledger"]
        stats = Counter()
        for node in g.subjects(RDF.type, sp.Invitation):
            k = rid(node)
            msg = init[k]
            event = init[msg["about"]]
            diag = diagnostics[who, k]
            assert diag["initial"] == msg["text"] == str(g.value(node, schema.name))
            assert rid(g.value(node, schema.about)) == event["id"]
            assert g.value(
                g.value(node, schema.about), schema.startDate
            ).toPython() == datetime.fromisoformat(event["start"])
            assert (
                diag["typed"] == writer[k]["text"]
                and diag["schedule"] == draft[k]["text"]
            )
            assert (
                diag["revised"]
                == revised[k]["text"]
                == str(updated.value(node, schema.name))
            )
            stats["messages"] += 1
            stats["guard_changes"] += int(diag["initial"] != diag["typed"])
            for stage in ["schedule", "raw", "typed", "initial", "revised"]:
                text = diag[stage]
                date = stated_day(text, 2026)
                time = stated_time(text)
                day_ok = date == event["start"][:10]
                time_ok = time == event["start"][11:16]
                if stage == "initial":
                    for field, val, match in [
                        ("date", date, day_ok),
                        ("time", time, time_ok),
                    ]:
                        assert ledger["message_" + field + "|" + k] == (
                            "missing" if val is None else "pass" if match else "flag"
                        )
                all_messages.append(
                    {
                        "history": who,
                        "planner": planner,
                        "id": k,
                        "stage": stage,
                        "date": int(day_ok),
                        "time": int(time_ok),
                        "both": int(day_ok and time_ok),
                        "wrong_date": int(bool(date) and not day_ok),
                        "wrong_time": int(bool(time) and not time_ok),
                    }
                )
        assert stats["messages"] == sum(r["kind"] == "message" for r in init.values())
        for node in g.subjects(RDF.type, sp.Transaction):
            stats["purchases"] += 1
            target = g.value(node, schema.about)
            if target is None or (target, RDF.type, sp.Trip) not in g:
                continue
            r = init[rid(node)]
            trip = init[rid(target)]
            dt = g.value(node, schema.orderDate).toPython()
            dep = g.value(target, schema.startDate).toPython()
            ret = g.value(target, schema.endDate).toPython()
            assert r["about"] == trip["id"] and trip["kind"] == "trip"
            assert (dt, dep, ret) == tuple(
                map(datetime.fromisoformat, [r["start"], trip["start"], trip["end"]])
            )
            assert (node, schema.about, target) in updated and all(
                updated.value(n, p) == g.value(n, p)
                for n, p in [
                    (node, schema.orderDate),
                    (target, schema.startDate),
                    (target, schema.endDate),
                ]
            )
            assert r == revised[r["id"]] == draft[r["id"]]
            when = "before" if dt < dep else "during" if dt <= ret else "after"
            trips.append(
                {
                    "history": who,
                    "planner": planner,
                    "trip": trip["id"],
                    "place": trip["place"],
                    "departure": dep.isoformat(),
                    "return_time": ret.isoformat(),
                    "purchase": r["id"],
                    "label": r["text"],
                    "timestamp": dt.isoformat(),
                    "amount_eur": r["amount"],
                    "timing": when,
                    "minutes_after_return": int((dt - ret).total_seconds() / 60)
                    if when == "after"
                    else "",
                }
            )
            stats[when] += 1
        assert stats["purchases"] == sum(r["kind"] == "purchase" for r in init.values())
        assert sum(r["history"] == who for r in trips) == sum(
            r["kind"] == "purchase"
            and init.get(r.get("about"), {}).get("kind") == "trip"
            for r in init.values()
        )
        row = dict(
            history=who,
            profile=profile,
            planner=planner,
            **{
                k: stats[k]
                for k in [
                    "messages",
                    "guard_changes",
                    "purchases",
                    "before",
                    "during",
                    "after",
                ]
            },
        )
        for stage in ["schedule", "raw", "typed", "initial", "revised"]:
            match = [
                r for r in all_messages if r["history"] == who and r["stage"] == stage
            ]
            for field in ["date", "time", "both", "wrong_date", "wrong_time"]:
                row[stage + "_" + field] = sum(r[field] for r in match)
        byhist.append(row)
    assert len(byhist) == 24 and len(all_messages) == 5 * len(diagnostics)
    for arm in ["S", "P"]:
        sample = [r for r in byhist if r["planner"] == arm]
        print(
            arm,
            "history totals",
            {k: sum(r[k] for r in sample) for k in list(sample[0])[3:9]},
        )
        for stage in ["schedule", "raw", "typed", "initial", "revised"]:
            cols = ["date", "time", "both", "wrong_date", "wrong_time"]
            result = {f: sum(r[stage + "_" + f] for r in sample) for f in cols}
            stages.append(
                dict(
                    planner=arm,
                    stage=stage,
                    messages=sum(r["messages"] for r in sample),
                    **result,
                )
            )
            print(stage, result)
        t = [r for r in trips if r["planner"] == arm]
        print(
            "linked trip counts",
            len({(r["history"], r["trip"]) for r in t}),
            len({r["history"] for r in t}),
            "fixed",
            Counter(r["timing"] for r in t if r["trip"] == "journey"),
        )
        print(
            "guard reasons",
            Counter(
                r["reasons"]
                for r in diagnostics.values()
                if r["planner"] == arm and r["typed"] != r["initial"]
            ).most_common(8),
        )
    for f in ["date", "time", "both"]:
        counts = {}
        for arm in ["S", "P"]:
            counts[arm] = {
                r["profile"]: 100 * r["initial_" + f] / r["messages"]
                for r in byhist
                if r["planner"] == arm
            }
        diff = [counts["P"][k] - v for k, v in counts["S"].items()]
        print(
            f,
            "S and P medians",
            *[round(median(v.values()), 2) for v in counts.values()],
            "P>S / ties / P<S",
            sum(x > 0 for x in diff),
            diff.count(0),
            sum(x < 0 for x in diff),
            "median paired difference",
            round(median(diff), 2),
        )
    for r in trips:
        if r["timing"] == "after":
            print(r)
    histories = csvrows(base / "confirmation12/report/history.csv")
    d = defaultdict(list)
    for r in histories:
        if r["arm"] in ["A", "B"]:
            d[r["profile"]].append(
                (1 if r["arm"] == "B" else -1)
                * 100
                * int(r["factual_net"])
                / int(r["messages"])
            )
    assert len(d) == 12 and all(len(v) == 4 for v in d.values())
    diff = [sum(v) / 2 for v in d.values()]
    print(
        "B-A:",
        mean(diff),
        "increased,unchanged,decreased:",
        sum(x > 0 for x in diff),
        diff.count(0),
        sum(x < 0 for x in diff),
    )
    write(out, "histories.csv", byhist)
    write(out, "stages.csv", stages)
    write(
        out,
        "trip-purchases.csv",
        sorted(trips, key=lambda r: (r["history"], r["timestamp"])),
    )
    write(
        out,
        "matched-evidence.csv",
        [{"profile": k, "net_per_100_B_minus_A": sum(v) / 2} for k, v in d.items()],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "replay", type=Path, help="Directory from replay_confirmation.py"
    )
    parser.add_argument("corrected", type=Path, help="Directory from revalidate_rdf.py")
    parser.add_argument(
        "output", type=Path, help="Destination for the four audit tables"
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use normal Python mode so that consistency checks run.")
    audit(args.replay, args.corrected, args.output)
