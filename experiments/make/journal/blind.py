"""Private keys stay with the coordinator. Each reviewer receives one offline HTML file."""

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from random import Random

from .analysis import ordinal_alpha
from .common import read, save, table


def render(plan, rows, focus):
    visible = {r["id"]: r for r in rows if r["id"] in focus}
    for r in list(visible.values()):
        if "about" in r:
            visible[r["about"]] = next(x for x in rows if x["id"] == r["about"])
    for r in rows:
        if r.get("about") in visible:
            visible[r["id"]] = r
    group = sorted(visible.values(), key=lambda x: (x["start"], x["kind"], x["id"]))
    ids = {x["id"]: f"R{i}" for i, x in enumerate(group, 1)}
    lines = []
    for r in group:
        role = {"meeting": "Other participant", "message": "Sender"}.get(
            r["kind"], "Contact"
        )
        n = plan["contacts"].get(r.get("contact"))
        parts = [r["start"].replace("T", " ")]
        if "end" in r:
            parts.append(
                "to "
                + (
                    r["end"][11:]
                    if r["end"][:10] == r["start"][:10]
                    else r["end"].replace("T", " ")
                )
            )
        if r.get("place"):
            parts.append(r["place"])
        if n:
            parts.append(f"{role} {n[0]} ({n[1]})")
        elif r["kind"] == "meeting":
            parts.append("No other participant listed")
        if "about" in r:
            parts.append("Refers to " + ids[r["about"]])
        lines.append(
            dict(
                code=ids[r["id"]],
                kind=r["kind"].title(),
                facts=" · ".join(parts),
                text=r["text"],
            )
        )
    return dict(profile=f"{plan['job']} in {plan['city']}", records=lines)


def bundles(holdout, previous, current):
    for rep in [1, 2]:
        d = holdout / f"set_{rep:02}"
        plan = read(d / "profile.json")
        for method in ["previous", "updated"]:
            rows = read(d / f"{method}_{rep:02}" / "final.json")
            for label in read(d / "oracle.json"):
                focus = [label["event"]] + label["children"]
                if label["category"] == "reschedule":
                    focus.extend(
                        r["id"]
                        for r in plan["commitments"]
                        if r["start"][:10] == label["date"]
                    )
                yield (
                    dict(
                        study="validation",
                        history=rep,
                        item=label["event"],
                        method=method,
                        problem=label["error"],
                        category=label["category"],
                    ),
                    render(plan, rows, focus),
                )
    for arm in ["S", "P"]:
        key = f"DE-frequent_traveler_{arm}_01"
        for root, method in [(previous, "previous"), (current, "updated")]:
            plan = read(root / key / "profile.json")
            for stage in ["initial", "revised"]:
                records = read(root / key / stage / "records.json")
                # Fixed study windows around the two common calendar anchors.
                for first in [12, 22]:
                    focus = [
                        x["id"]
                        for x in records
                        if int(x["start"][8:10]) <= first + 2
                        and int(x.get("end", x["start"])[8:10]) >= first
                    ]
                    if focus:
                        yield (
                            dict(
                                study="pilot",
                                history=arm,
                                item=first,
                                method=method,
                                stage=stage,
                            ),
                            render(plan, records, focus),
                        )


def prepare(holdout, previous, current, out):
    pool = {}
    links = defaultdict(list)
    for meta, view in bundles(holdout, previous, current):
        uid = hashlib.sha256(json.dumps(view, sort_keys=True).encode()).hexdigest()[:20]
        pool[uid] = view
        links[uid].append(meta)
    out.mkdir(exist_ok=True, parents=True)
    spec = {}
    for i, person in enumerate("AB"):
        rng = Random(471194 + i)
        items = list(pool)
        rng.shuffle(items)
        keys = {
            f"Q{n:05d}": uid
            for n, uid in zip(rng.sample(range(10000, 99999), len(items)), items)
        }
        spec[person] = keys
        data = dict(
            person=person, items=[dict(id=k, **pool[v]) for k, v in keys.items()]
        )
        payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        (out / f"review-{person}.html").write_text(
            Path(__file__)
            .with_name("blind.html")
            .read_text()
            .replace("__PAYLOAD__", payload)
        )
    save(out / "coordinator-key.json", dict(codes=spec, links=links))
    return len(pool)


def score(out, files):
    key = read(out / "coordinator-key.json")
    results = {}
    for file in files:
        reply = read(file)
        who = reply["person"]
        if (
            who not in key["codes"]
            or who in results
            or set(reply["answers"]) != set(key["codes"][who])
        ):
            raise ValueError("Require one complete A and one complete B form")
        res = {}
        for code, response in reply["answers"].items():
            if (
                response["consistent"] not in ["yes", "no", "unclear"]
                or response["plausible"] not in ["1", "2", "3", "4", "5", "unclear"]
                or not response["reason"].strip()
            ):
                raise ValueError("Incomplete review " + code)
            res[key["codes"][who][code]] = response
        results[who] = res
    if set(results) != {"A", "B"}:
        raise ValueError("Two independent reviewers required")
    detail = []
    for uid, labels in key["links"].items():
        for label in labels:
            detail.append(
                {
                    **dict(
                        study="",
                        history="",
                        item="",
                        method="",
                        problem="",
                        category="",
                        stage="",
                    ),
                    **label,
                    **{
                        k + "_" + who: row[uid][k]
                        for who, row in results.items()
                        for k in ["consistent", "plausible", "reason"]
                    },
                }
            )
    table(out / "human-ratings.csv", detail)
    pairs = [
        tuple(int(results[w][uid]["plausible"]) for w in "AB")
        for uid in key["links"]
        if all(results[w][uid]["plausible"] != "unclear" for w in "AB")
    ]
    exact = [
        results["A"][k]["consistent"] == results["B"][k]["consistent"]
        for k in key["links"]
        if all(results[w][k]["consistent"] != "unclear" for w in "AB")
    ]
    save(
        out / "agreement.json",
        dict(
            unique_cases=len(key["links"]),
            rated_pairs=len(pairs),
            ordinal_alpha=ordinal_alpha(pairs),
            consistency_pairs=len(exact),
            consistency_agreement=sum(exact) / len(exact) if exact else None,
        ),
    )
