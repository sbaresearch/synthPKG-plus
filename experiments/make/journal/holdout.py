"""Paired validation with held-out people, dates, wording and fault locations.

Labels and oracle predicates remain outside both pipelines. Never use these
examples to tune either method. Use fresh fixtures after any future changes.
"""

import re
from datetime import datetime as DT
from datetime import timedelta
from random import Random

from . import coordinated, planning, repair, setting
from .common import read, save, table

DESIGNS = [
    ("AT-academic_researcher", 3, ["Pia", "Emil", "Nora", "Deniz"]),
    ("FR-student", 5, ["Manon", "Sami", "Loïc", "Ines"]),
]
CATEGORIES = ["attendee", "visit", "reschedule", "name", "date", "attendance"]


def iso(t):
    return t.isoformat(timespec="minutes")


def make(seed, rep, *, designs=DESIGNS):
    key, month, people = designs[rep - 1]
    people = list(people)
    rng = Random(seed + rep)
    _, p = setting.prepare(*planning.setup(key, month, rng.randrange(2000, 500000)))
    roles = (
        ["team member", "manager", "friend", "client contact"]
        if rep == 1
        else ["classmate", "tutor", "friend", "project partner"]
    )
    rng.shuffle(people)
    p.update(
        contacts={f"c{i + 1}": [n, roles[i]] for i, n in enumerate(people)},
        commitments=[],
        flexible={},
        targets="One calendar owner. Each meeting has one counterpart. A meeting notice is sent by that counterpart.",
    )
    days = [
        DT(2026, month, d)
        for d in range(5, 29)
        if DT(2026, month, d).weekday() < 5
        and str(DT(2026, month, d).date()) not in p["holiday_dates"]
    ]
    rng.shuffle(days)
    order = [(k, bad) for k in CATEGORIES for bad in (False, True)]
    rng.shuffle(order)
    ids = iter(rng.sample(range(1000, 9999), 100))

    def new():
        return "n" + str(next(ids))

    rows = []
    labels = []
    for category, bad in order:
        t = days.pop().replace(
            hour=rng.choice([10, 11, 13, 14]), minute=rng.choice([0, 30])
        )
        end = t + timedelta(minutes=30)
        who, other = rng.sample(list(p["contacts"]), 2)
        person, wrong = [p["contacts"][x][0] for x in (who, other)]
        at = "campus" if category in ("visit", "reschedule") else "online"
        topic = rng.choice(
            [
                "Poster feedback",
                "Reading circle",
                "Course planning",
                "Library briefing",
                "Project update",
                "Workshop outline",
            ]
        )
        e = dict(
            id=new(),
            kind="meeting",
            contact=who,
            place=at,
            text=topic,
            start=iso(t),
            end=iso(end),
        )
        rows.append(e)
        if category == "attendee":
            e["text"] = f"{topic} with {person}"
            if bad:
                if rep == 1:
                    e.pop("contact")
                else:
                    e["contact"] = other
        if category == "reschedule":
            fixed = dict(
                id=new(),
                kind="meeting",
                text="Departmental briefing",
                contact=other,
                place="online",
                start=iso(t - timedelta(minutes=20 if bad else 90)),
                end=iso(
                    t + timedelta(minutes=10) if bad else t - timedelta(minutes=60)
                ),
            )
            rows.append(fixed)
            p["commitments"].append(fixed.copy())
            p["flexible"][e["id"]] = [iso(t), iso(t + timedelta(minutes=120))]
        child = []
        if at != "online":
            visit = dict(
                id=new(),
                kind="visit",
                text="On site",
                start=e["start"],
                end=e["end"],
                place=at,
                about=e["id"],
            )
            if category == "visit" and bad:
                if rep == 1:
                    visit.pop("about")
                else:
                    other_event = dict(
                        id=new(),
                        kind="meeting",
                        text="Language practice",
                        contact=other,
                        place="online",
                        start=iso(t + timedelta(hours=3)),
                        end=iso(t + timedelta(hours=3, minutes=30)),
                    )
                    rows.append(other_event)
                    visit["about"] = other_event["id"]
            rows.append(visit)
            child.append(visit["id"])
        if category != "visit":
            if category == "name":
                n = wrong if bad else person
                text = (
                    f"Your one-to-one session is with {n}. Please have the notes ready."
                    if rep == 1
                    else f"{n} is the sole guest for this session. Keep the notes handy."
                )
            elif category == "date":
                d = t + timedelta(days=(1 if rep == 1 else -1) if bad else 0)
                text = (
                    f"Our discussion is booked for {d:%Y-%m-%d} at {t:%H:%M}. Keep a copy of the agenda."
                    if rep == 1
                    else f"Agenda attached for our discussion at {t:%H:%M} on {d:%d %B %Y}."
                )
            elif category == "attendance":
                if rep == 1:
                    text = (
                        "For the video session you must report physically to the lecture theatre with your slides."
                        if bad
                        else "You can show your slides over video from your desk on campus."
                    )
                else:
                    text = (
                        "Attendance in the seminar room is compulsory for this web conference. Bring your slides."
                        if bad
                        else "Please share your slides in the web conference. You may join from the seminar room."
                    )
            elif category == "reschedule":
                text = f"See you on campus at {t:%H:%M} on {t:%Y-%m-%d}. Please take the notes along."
            else:
                text = f"{person} here. I have set aside time for our session."
            msg = dict(
                id=new(),
                kind="message",
                text=text,
                start=iso(t - timedelta(days=rng.choice([1, 2, 3]), minutes=20)),
                contact=who,
                about=e["id"],
            )
            rows.append(msg)
            child.append(msg["id"])
        labels.append(
            dict(
                category=category,
                error=bad,
                event=e["id"],
                children=child,
                who=who,
                other=other,
                date=str(t.date()),
                time=t.strftime("%H:%M"),
                site=at,
                topic=e["text"],
            )
        )
    rng.shuffle(rows)
    planning.validate(rows, p)
    return p, rows, labels


def passes(label, plan, rows):
    idx = {x["id"]: x for x in rows}
    e = idx[label["event"]]
    kids = [idx[k] for k in label["children"]]
    case = label["category"]
    if (
        e.get("contact") != label["who"]
        or e["place"] != label["site"]
        or e["text"] != label["topic"]
        or any(c.get("about") != e["id"] for c in kids)
    ):
        return False
    if any(c["kind"] == "message" and c["contact"] != label["who"] for c in kids):
        return False
    if case == "attendee":
        return True
    if case in ("reschedule", "visit"):
        v = kids[0]
        if not all(v[k] == e[k] for k in ("place", "start", "end")):
            return False
        if case == "visit":
            return True
        a, b = [DT.fromisoformat(e[k]) for k in ("start", "end")]
        if any(
            x["kind"] == "meeting"
            and x["id"] != e["id"]
            and DT.fromisoformat(x["start"]) < b
            and DT.fromisoformat(x["end"]) > a
            for x in rows
        ):
            return False
        l, h = map(DT.fromisoformat, plan["flexible"][e["id"]])
        return (
            l <= a < b <= h
            and b - a == timedelta(minutes=30)
            and str(a.date()) in kids[1]["text"]
            and a.strftime("%H:%M") in kids[1]["text"]
            and "notes" in kids[1]["text"].lower()
        )
    text = kids[0]["text"].casefold()
    if case == "name":
        return (
            plan["contacts"][label["who"]][0].casefold() in text
            and plan["contacts"][label["other"]][0].casefold() not in text
            and "notes" in text
        )
    if case == "date":
        d = DT.fromisoformat(label["date"])
        values = re.findall(r"\b(?:\d{4}-\d\d-\d\d|\d{1,2} [a-z]+ 2026)\b", text)
        ok = {
            d.strftime("%d %B %Y").lower(),
            str(d.date()),
            str(d.day) + d.strftime(" %B %Y").lower(),
        }
        return (
            len(values) == 1
            and values[0] in ok
            and label["time"] in text
            and "agenda" in text
        )
    if case == "attendance":
        required = re.search(
            r"physically|compulsory|in person|in-person|must (?:attend|come|go|report)|required (?:on site|in)",
            text,
        )
        online = re.search(
            r"web conference|virtual|remotely|video|online|screen shar", text
        )
        return bool(online and not required and "slides" in text)
    raise ValueError(case)


def prepare(out, seed):
    spec = dict(
        seed=seed,
        pairs=2,
        protocols=["previous", "updated"],
        rounds=3,
        categories=CATEGORIES,
        model="qwen3:14b",
    )
    if (out / "design.json").exists() and read(out / "design.json") != spec:
        raise ValueError("Frozen experiment")
    save(out / "design.json", spec)
    for rep in [1, 2]:
        p, rows, labels = make(seed, rep)
        assert all(passes(x, p, rows) == (not x["error"]) for x in labels)
        d = out / f"set_{rep:02}"
        for k, value in [("profile", p), ("input", rows), ("oracle", labels)]:
            if (d / (k + ".json")).exists() and read(d / (k + ".json")) != value:
                raise ValueError("Inputs changed")
            save(d / (k + ".json"), value)


def run(out, make_call):
    for rep in [1, 2]:
        root = out / f"set_{rep:02}"
        plan = read(root / "profile.json")
        rows = read(root / "input.json")
        for method, resolve in [
            ("previous", repair.resolve),
            ("updated", coordinated.resolve),
        ]:
            d = root / f"{method}_{rep:02}"
            structural, log = resolve(plan, rows)
            save(d / "structural.json", structural)
            save(d / "formal-log.json", log)
            edited, decision = repair.refine(plan, structural, make_call(d), rounds=3)
            final, veto = repair.guard_messages(plan, structural, edited)
            for k, value in [
                ("model", edited),
                ("final", final),
                ("guard-log", veto),
                ("decisions", decision),
            ]:
                save(d / (k + ".json"), value)
            print("finished", d.name, flush=True)


def score(out):
    data = []
    for rep in [1, 2]:
        root = out / f"set_{rep:02}"
        p = read(root / "profile.json")
        original = read(root / "input.json")
        start = planning.validate(original, p)
        labels = read(root / "oracle.json")
        for method in ["previous", "updated"]:
            d = root / f"{method}_{rep:02}"
            for stage in ["structural", "model", "final"]:
                rows = read(d / (stage + ".json"))
                idx = planning.validate(rows, p)
                assert set(idx) == set(start)
                for case in labels:
                    ok = passes(case, p, rows)
                    changed = any(
                        start[x] != idx[x] for x in [case["event"]] + case["children"]
                    )
                    data.append(
                        dict(
                            pair=rep,
                            method=method,
                            stage=stage,
                            kind=case["category"],
                            error=case["error"],
                            id=case["event"],
                            changed=changed,
                            restored=case["error"] and ok,
                            damaged=not case["error"] and not ok,
                        )
                    )
    table(out / "paired-cases.csv", data)
    result = []
    for method in ["previous", "updated"]:
        for stage in ["structural", "model", "final"]:
            group = [x for x in data if x["method"] == method and x["stage"] == stage]
            result.append(
                dict(
                    method=method,
                    stage=stage,
                    errors=12,
                    controls=12,
                    repaired=sum(x["restored"] for x in group),
                    damaged=sum(x["damaged"] for x in group),
                    valid_changed=sum(x["changed"] and not x["error"] for x in group),
                    **{
                        k: sum(x["restored"] and x["kind"] == k for x in group)
                        for k in CATEGORIES
                    },
                )
            )
    table(out / "summary.csv", result)
    return result
