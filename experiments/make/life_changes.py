"""Four-year temporal regression study. Recompute expectations from transition dates.
Run with the repository root on PYTHONPATH. No model or network required.
"""

import argparse
import csv
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from privpkg.namespaces import LLMP, NAMED_GRAPHS
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import SCHEMA as S
from privpkg.timeline.generate import generate_dataset
from rdflib import RDF

START, END = date(2023, 1, 1), date(2026, 12, 31)
DAY = timedelta(days=1)


# Paired shifts cross monthly samples and include the leap day and year boundary.
def designs():
    for k, (a, b, r) in enumerate(
        [
            ("2023-12-31", "2024-02-29", "2025-01-01"),
            ("2024-03-12", "2024-10-16", "2025-06-25"),
            ("2024-07-01", "2025-03-01", "2025-11-30"),
            ("2025-01-01", "2025-11-25", "2024-02-29"),
        ]
    ):
        a, b, r = map(date.fromisoformat, (a, b, r))
        for j, (job, move) in enumerate([(a, b), (b, a), (a, a)]):
            yield 3 * k + j, dict(job=job, move=move, retirement=r)


def scenario(i, t):
    names = ["Linz", "Wels", "Steyr", "Salzburg", "Graz", "Leoben"]
    cities = names[2 * (i % 3) : 2 * (i % 3) + 2]
    wages = [2200 + 90 * i, 2600 + 85 * i, 3100 + 40 * i, 1700 + 20 * i]
    d = dict(
        id=f"changes-{i}",
        start=str(START),
        end=str(END),
        currency="EUR",
        people={"a": f"Employee {i}", "b": f"Colleague {i}"},
        organisations={"x": f"Office {i}", "y": f"Studio {i}", "fund": "Pension fund"},
        assets={
            key: dict(kind="property", city=city, name=city + " apartment")
            for key, city in zip(("first", "second"), cities)
        },
        periods=[],
    )

    def add(key, owner, kind, field, new, **args):
        p = dict(
            id=key,
            owner=owner,
            kind=kind,
            name=key,
            start=str(t[field] if new else date(2021, 1, 1)),
            **args,
        )
        if not new:
            p["end"] = str(t[field] - DAY)
        d["periods"].append(p)

    for n in range(2):
        add(
            ["old", "new"][n],
            "a",
            "job",
            "job",
            n,
            agent=["x", "y"][n],
            workMode="onsite",
            workplace=cities[n],
            monthly=wages[n],
        )
        add(
            ["home1", "home2"][n],
            "a",
            "residence",
            "move",
            n,
            asset=["first", "second"][n],
            tenure="rental",
        )
    add(
        "last",
        "b",
        "job",
        "retirement",
        False,
        agent="x",
        workplace=cities[0],
        workMode="remote",
        monthly=wages[2],
    )
    add(
        "pension", "b", "retirement", "retirement", True, agent="fund", monthly=wages[3]
    )
    return d


def expected(data, t):
    amounts = {p["id"]: p["monthly"] for p in data["periods"] if "monthly" in p}
    expected = {}

    # Count by person, event category and calendar date. No selection by role URI.
    def weekday(day):
        while day.isoweekday() > 5:
            day -= DAY
        return day

    for y in range(START.year, END.year + 1):
        for m in range(1, 13):
            review = weekday(date(y, m, 12))
            trip = weekday(date(y, m, 16))
            pay = date(y, m, 25)
            for person in ("a", "b"):

                def employment(day):
                    if person == "b":
                        return (
                            ("last", "x")
                            if day < t["retirement"]
                            else ("pension", "fund")
                        )
                    return ("old", "x") if day < t["job"] else ("new", "y")

                role, payer = employment(pay)
                expected[person, "income", pay] = (
                    role,
                    payer,
                    amounts[role],
                    "pension" if role == "pension" else "salary",
                )
                if person == "a" or review < t["retirement"]:
                    role, org = employment(review)
                    expected[person, "review", review] = (role, role, org, org, person)
            expected["a", "commute", trip] = (
                "old" if trip < t["job"] else "new",
                "home1" if trip < t["move"] else "home2",
            )
    return expected


def observe(data, t):
    ds = generate_dataset(data)
    g = ds.graph(NAMED_GRAPHS["observed_pkg"])
    private = ds.graph(NAMED_GRAPHS["private_truth"])

    def slug(v):
        return str(v).split("/")[-1]

    def single(it):
        items = list(it)
        if len(items) != 1:
            raise ValueError(f"Expected unique value, received {items}")
        return items[0]

    def one(o, p):
        return single(g.objects(o, p))

    def ref(o, p):
        return slug(one(o, p))

    result = {}
    for n, period in g.subject_objects(SP.period):
        kind = str(one(n, SP.kind))
        owner = ref(period, SP.owner)
        node = slug(period)
        if kind in ("salary", "pension"):
            day = one(n, S.orderDate).toPython()
            item = (node, ref(n, S.sender), one(n, S.price).toPython(), kind)
            kind = "income"
            if ref(n, S.recipient) != owner:
                raise ValueError("Wrong payee")
        else:
            day = one(n, S.startDate).toPython()
            if kind == "review":
                invite = single(g.subjects(S.about, n))
                sent = one(invite, S.dateCreated).toPython()
                if not one(period, S.startDate).toPython() <= sent <= day:
                    raise ValueError("Invitation outside role or after event")
                item = (
                    node,
                    ref(n, SP.underRole),
                    ref(n, S.organizer),
                    ref(invite, S.sender),
                    ref(invite, S.recipient),
                )
            elif kind == "commute":
                item = (node, ref(n, SP.atHome))
            else:
                raise ValueError(kind)
        key = owner, kind, day
        if key in result:
            raise ValueError("Duplicate " + str(key))
        result[key] = item
    phases = Counter()
    for person, phase in g.subject_objects(LLMP.hasLifeEvent):
        begin = one(phase, S.startDate).toPython()
        end = one(phase, S.endDate).toPython()
        phases[
            slug(person),
            begin,
            end,
            tuple(sorted(slug(x) for x in g.objects(phase, SP.sourcePeriod))),
        ] += 1
    want = Counter()
    for person, cuts in [("a", [t["job"], t["move"]]), ("b", [t["retirement"]])]:
        days = sorted({START, *cuts, END + DAY})
        for d, e in zip(days, days[1:]):
            roles = (
                [
                    "old" if d < t["job"] else "new",
                    "home1" if d < t["move"] else "home2",
                ]
                if person == "a"
                else ["last" if d < t["retirement"] else "pension"]
            )
            want[person, d, e - DAY, tuple(sorted(roles))] += 1
    events = Counter(
        (
            str(private.value(n, SP.kind)),
            private.value(n, SP.lifeEventDate).toPython(),
            slug(private.value(n, SP.affectedPeriod)),
        )
        for n in private.subjects(RDF.type, SP.Transition)
    )
    target = Counter(
        [
            ("job_change", t["job"], "new"),
            ("move", t["move"], "home2"),
            ("retire", t["retirement"], "pension"),
        ]
    )
    return result, dict(
        triples=len(g),
        phases=sum(want.values()),
        phase_errors=sum((want - phases).values()) + sum((phases - want).values()),
        transition_errors=sum((target - events).values())
        + sum((events - target).values()),
    )


def run(out):
    out.mkdir(exist_ok=True, parents=True)
    rows = []
    for i, base in designs():
        for field in ("baseline", "job", "move", "retirement"):
            t = base.copy()
            if field != "baseline":
                t[field] += 91 * DAY
            data = scenario(i, t)
            truth = expected(data, t)
            result, meta = observe(data, t)
            if field == "baseline":
                reference, original = truth, result
            keys = truth.keys() | reference.keys() | result.keys() | original.keys()
            change = {k for k in keys if reference.get(k) != truth.get(k)}
            affected = {k for k in keys if original.get(k) != result.get(k)}
            correct = {
                k
                for k in keys
                if truth.get(k) == result.get(k) and original.get(k) == reference.get(k)
            }
            earlier = {k for k in keys if field != "baseline" and k[2] < base[field]}
            rows.append(
                dict(
                    case=i,
                    variant=field,
                    **t,
                    **meta,
                    expected=len(truth),
                    reviews=sum(k[1] == "review" for k in truth),
                    missing=len(truth.keys() - result.keys()),
                    extra=len(result.keys() - truth.keys()),
                    wrong=sum(
                        result[k] != truth[k] for k in result.keys() & truth.keys()
                    ),
                    required_changes=len(change),
                    correct_changes=len(change & affected & correct),
                    unaffected=len(keys - change),
                    unintended=len(affected - change),
                    earlier=len(earlier),
                    earlier_changed=len(earlier & affected),
                )
            )
    with (out / "comparisons.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    totals = {
        field: {
            key: sum(r[key] for r in rows if r["variant"] == field)
            for key in list(rows[0])[5:]
        }
        for field in ("baseline", "job", "move", "retirement")
    }
    (out / "totals.json").write_text(json.dumps(totals, indent=2) + "\n")
    print(totals)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
