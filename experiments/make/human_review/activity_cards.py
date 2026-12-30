"""Blinded activity comparisons. Sampling reads edits and source records only."""

import gzip
import hashlib
import json
import random
from datetime import datetime
from pathlib import Path

FROZEN = Path(__file__).resolve().parents[1] / "results/behavioural-full"


def display(row, profile):
    result = {k: row.get(k, "") for k in ("start", "end", "text", "place")}
    if row.get("contact"):
        result["who"] = " · ".join(profile["contacts"][row["contact"]])
    return result


def card(data, after, ids):
    p, before = data["plan"], data["rows"]
    source = {r["id"]: r for r in before}
    final = {r["id"]: r for r in after}
    ids = sorted(ids, key=lambda x: source[x]["start"])
    a, b = ([d[i] for i in ids] for d in (source, final))
    assert all(r["kind"] == "meeting" and r["text"] == s["text"] for r, s in zip(a, b))
    # Context comes solely from the pre-edit calendar. No version-specific hints.
    others = [
        r for r in before if r["kind"] in {"trip", "meeting"} and r["id"] not in ids
    ]
    others.extend(r for r in data["schedule"] if r["kind"] == "health")
    others.sort(key=lambda r: r["start"])
    targets = sorted({r["start"] for r in a + b})

    def nearest(rows, t):
        stamp = datetime.fromisoformat(t)
        return min(rows, key=lambda r: abs(datetime.fromisoformat(r["start"]) - stamp))

    evidence = []
    for t in targets if len(targets) <= 2 else [targets[0], targets[-1]]:
        if others:
            evidence.append(nearest(others, t))
    # Nearest other interaction with each candidate. Same evidence for both orders.
    for person in sorted({r["contact"] for r in a + b if "contact" in r}):
        possible = [r for r in others if r.get("contact") == person]
        if possible:
            evidence.append(nearest(possible, targets[0]))

    def render(rows):
        return [display(r, p) for r in rows]

    day_hours = {}
    for r in a + b:
        if r["place"] == "online":
            continue
        from journal.behaviour import hours_for

        d = datetime.fromisoformat(r["start"]).date()
        hours = hours_for(p, r["place"], d)
        if hours:
            day_hours[f"{r['place']} · {d}"] = "–".join(hours)
    return dict(
        profile={
            k: p[k] for k in ("city", "job", "weekly_hours", "work_mode", "interests")
        },
        context=render([r for r in others if r in evidence]),
        calendar=render(others),
        hours=day_hours if len(day_hours) <= 2 else {},
        left=render(a),
        right=render(b),
    )


def activity_cases():
    file = FROZEN / "evidence.json.gz"
    assert (
        hashlib.sha256(file.read_bytes()).hexdigest()
        == json.loads((FROZEN / "checksums.json").read_text())[file.name]
    )
    with gzip.open(file, "rt") as stream:
        archive = json.load(stream)
    rng = random.Random(47913)
    chosen = {}
    unused = {"S": [], "P": []}
    for history, data in sorted(archive["inputs"].items()):
        if not history.endswith(("_S_01", "_P_01")):
            continue
        changed = False
        for model in ["mini", "astra"]:
            product = archive["outputs"][history][model]
            actions = product["accepted"]
            if not actions:
                continue
            changed = True
            # Include timing where available, then one draw per model and history.
            timing = [g for g in actions if g["choice"].startswith("start=")]
            action = rng.choice(timing or actions)
            identity = (history, tuple(action["ids"]), action["choice"])
            visible = card(data, product["after"], action["ids"])
            if identity in chosen:
                assert chosen[identity][0] == visible
                chosen[identity][1]["models"].append(model)
            else:
                chosen[identity] = (
                    visible,
                    dict(
                        history=history,
                        events=action["ids"],
                        models=[model],
                        field=action["choice"].split("=")[0],
                        control=False,
                    ),
                )
        if not changed:
            unused[history[-4]].append(history)
    pairs = list(chosen.values())
    assert len(pairs) == 13 and len({m["history"] for _, m in pairs}) == 12
    positions = ["A", "B"] * 6 + ["A"]
    rng.shuffle(positions)
    for planner in "SP":
        h = rng.choice(unused[planner])
        data = archive["inputs"][h]
        e = rng.choice(
            [
                r
                for r in data["rows"]
                if r["kind"] == "meeting" and r.get("contact") and r["id"] != "review"
            ]
        )
        pairs.append(
            (
                card(data, data["rows"], [e["id"]]),
                dict(
                    history=h,
                    events=[e["id"]],
                    models=[],
                    field="control",
                    control=True,
                ),
            )
        )
    packed = list(zip(pairs, positions + ["A", "B"]))
    rng.shuffle(packed)
    cards, key = {}, {}
    for n, ((v, k), side) in enumerate(packed, 1):
        code = f"B{n:02}"
        cards[code] = dict(v, id=code)
        key[code] = dict(k, left_is_original_for=side)
    return cards, key
