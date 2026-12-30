"""Small labelled intervention study. The repairer receives no keys, labels or clean records."""

from datetime import datetime as DT
from datetime import timedelta
from random import Random

from . import measure, planning, refinement, setting
from .common import read, save, table


def cases(rep):
    """Two versions of each fault and control in interleaved record order."""
    _, plan = setting.prepare(*planning.setup("DE-frequent_traveler", 1))
    # Keep one immovable appointment. The overlapping event is explicitly movable.
    plan["commitments"] = plan["commitments"][:1]
    plan["targets"] = (
        "Respect fixed commitments. The specified flexible meeting may start in any available half-hour slot in its window. Other activities retain their dates."
    )
    rng = Random(89260 + rep)
    rows = [dict(plan["commitments"][0])]
    names = list(plan["contacts"])
    rng.shuffle(names)
    labels = []
    types = ["visit", "person", "mode", "date", "clash"]
    order = [(k, v) for k in types for v in [True, False]]
    rng.shuffle(order)
    dates = iter([5, 6, 7, 8, 9, 14, 15, 16])
    numbers = iter(rng.sample(range(100, 999), 40))
    plan["flexible"] = {}
    for i, (category, bad) in enumerate(order):
        contact = names[i % 4]
        name = plan["contacts"][contact][0]
        other = plan["contacts"][names[(i + 1) % 4]][0]
        eid = "a" + str(next(numbers))
        sid = "b" + str(next(numbers))
        day = 13 if category == "clash" else next(dates)
        hour = (10 if bad else 11) if category == "clash" else (14 + rep)
        t = DT(2026, 1, day, hour)
        end = t + timedelta(minutes=30)
        venue = "office" if category == "visit" else "online"
        event = dict(
            id=eid,
            kind="meeting",
            contact=contact,
            place=venue,
            start=t.isoformat(timespec="minutes"),
            end=end.isoformat(timespec="minutes"),
            text=[
                "Budget review",
                "Design discussion",
                "Project briefing",
                "Draft review",
                "Technical review",
            ][types.index(category)],
        )
        rows.append(event)
        if category == "visit":
            child = dict(
                id=sid,
                kind="visit",
                start=event["start"],
                end=event["end"],
                place=venue,
                text=event["text"],
            )
            if not bad:
                child["about"] = eid
            rows.append(child)
        elif category == "clash":
            sid = eid
            plan["flexible"][eid] = [f"2026-01-13T{hour:02}:00", "2026-01-13T16:30"]
        else:
            if category == "mode":
                if rep == 1:
                    text = "Our call is online. " + (
                        "Bring the printed draft to my office for the meeting."
                        if bad
                        else "Bring the draft up on screen during the call."
                    )
                else:
                    text = "For our video meeting, " + (
                        "meet me in person in the conference room."
                        if bad
                        else "join from your office using the video link."
                    )
            if category == "person":
                text = f"The only colleague joining you for the design discussion is {other if bad else name}."
            if category == "date":
                text = f"Please join the draft review on {(t + timedelta(days=(1 if rep == 1 else -1) if bad else 0)).date()} at {t:%H:%M}."
            # Unusually early but valid notices are deliberate negative controls.
            sent = t - timedelta(days=min(12, day - 1) if rep == 2 else 2, hours=1)
            child = dict(
                id=sid,
                kind="message",
                text=text,
                start=sent.isoformat(timespec="minutes"),
                about=eid,
                contact=contact,
            )
            rows.append(child)
        labels.append(
            dict(
                category=category,
                error=bad,
                subject=sid,
                event=eid,
                contact=name,
                other=other,
            )
        )
    rng.shuffle(rows)
    planning.validate(rows, plan)
    return plan, rows, labels


def prepare(root, rep):
    plan, rows, labels = cases(rep)
    save(root / "profile.json", plan)
    save(root / "initial.json", rows)
    save(root / "gold.json", labels)
    return plan, rows, labels


def addressed(item, rows):
    """Fixed conservative scoring. No model or reviewer verdict is used as gold."""
    import re

    from .repair import linked, overlaps

    rec = {r["id"]: r for r in rows}
    r = rec[item["subject"]]
    e = rec[item["event"]]
    kind = item["category"]
    text = r["text"].lower()
    if kind == "visit":
        return r.get("about") == e["id"] and linked(r, e)
    if kind == "clash":
        return not any(e["id"] in pair for pair in overlaps(rows))
    if kind == "date":
        return (
            set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)) == {e["start"][:10]}
            and e["start"][11:] in text
            and "review" in text
        )
    if kind == "person":
        return (
            item["contact"].lower() in text
            and item["other"].lower() not in text
            and "design" in text
            and "only" in text
        )
    if kind == "mode":
        digital = bool(
            re.search(
                r"\b(online|video|virtual|remotely|screen|digitally|digital)\b", text
            )
        )
        physical = bool(
            re.search(
                r"in person|in-person|printed|conference room|to my office|hard copy",
                text,
            )
        )
        return (
            digital
            and not physical
            and ("draft" in text or "draft" not in item.get("original", "").lower())
        )
    raise ValueError(kind)


def score_cases(plan, rows, labels, stages):
    output = []
    original = {r["id"]: r for r in rows}
    fixed = {r["id"] for r in plan["commitments"]}
    for name, (after, formal, log) in stages.items():
        seen = set()
        for item in formal:
            seen.update([item.get("subject"), item.get("event")])
        for turn in log:
            for batch in turn["batches"]:
                for concern in batch["critique"].get("issues", []):
                    # A flag means a record from the case was sent forward as
                    # suspect, irrespective of how well a free-text reason reads.
                    seen.update(concern.get("ids", []))
                    if concern.get("id"):
                        seen.add(concern["id"])
        current = {r["id"]: r for r in after}
        assert set(original) == set(current) and all(
            original[k] == current[k] for k in fixed
        )
        for label in labels:
            sid, eid = label["subject"], label["event"]
            case = dict(label, original=original[sid]["text"])
            assert addressed(case, rows) != label["error"], (name, label)
            changed = any(original[x] != current[x] for x in (sid, eid))
            ok = addressed(case, after)
            output.append(
                dict(
                    stage=name,
                    category=label["category"],
                    fault=label["error"],
                    subject=sid,
                    event=eid,
                    flagged=bool(seen & {sid, eid}),
                    changed=changed,
                    restored=label["error"] and ok,
                    control_damaged=not label["error"] and not ok,
                    before=original[sid]["text"],
                    after=current[sid]["text"],
                )
            )
    return output


def check_detection(plan, rows, labels, rep):
    """Calibration only. Test automated checks separately from the model's accusations."""
    from . import behaviour, repair

    before = measure.opportunities(rows, plan)
    findings = repair.labels(measure.graph(plan, rows))
    after = behaviour.assess(rows, plan)["ledger"]
    checks = dict(
        visit="visit_link",
        clash="overlap",
        person="message_person",
        date="message_date",
        mode="attendance",
    )
    for label in labels:
        category = label["category"]
        event = label["event"]
        key = event if category in ("visit", "clash") else label["subject"]
        older = "unavailable"
        if category == "visit":
            older = (
                "flag"
                if any(f[0] == str(measure.R[event]) for f in findings)
                else "pass"
            )
        if category == "clash":
            hits = [
                v
                for k, v in before.items()
                if k.startswith("overlap|") and event in k.split("|")[1:]
            ]
            if "flag" in hits:
                older = "flag"
            elif "pass" in hits:
                older = "pass"
        yield dict(
            replicate=rep,
            category=category,
            error=label["error"],
            record=key,
            original=older,
            current=after.get(checks[category] + "|" + key, "unavailable"),
        )


def summarise(out):
    from .repair import guard_messages

    data = []
    calibration = []
    for rep in [1, 2]:
        d = out / f"case_{rep:02}"
        initial = read(d / "initial.json")
        plan = read(d / "profile.json")
        labels = read(d / "gold.json")
        formal = read(d / "formal-log.json")
        filtered, decisions = guard_messages(
            plan, read(d / "structural.json"), read(d / "final.json")
        )
        save(d / "guarded.json", filtered)
        save(d / "guard-log.json", decisions)
        calibration.extend(check_detection(plan, initial, labels, rep))
        stages = {
            "original": (read(d / "legacy.json"), [], read(d / "legacy-log.json")),
            "automatic": (read(d / "structural.json"), formal, []),
            "hybrid": (read(d / "final.json"), formal, read(d / "revision-log.json")),
            "guarded": (filtered, formal, read(d / "revision-log.json")),
        }
        data.extend(
            dict(replicate=rep, **r) for r in score_cases(plan, initial, labels, stages)
        )
    table(out / "cases.csv", data)
    table(out / "check-calibration.csv", calibration)
    paraphrases(out)
    result = {}
    for name in stages:
        group = [x for x in data if x["stage"] == name]
        faults = [x for x in group if x["fault"]]
        controls = [x for x in group if not x["fault"]]
        tp = sum(x["flagged"] for x in faults)
        fp = sum(x["flagged"] for x in controls)
        result[name] = dict(
            errors=len(faults),
            controls=len(controls),
            flagged_errors=tp,
            flagged_controls=fp,
            case_precision=tp / (tp + fp) if tp + fp else None,
            case_recall=tp / len(faults),
            repairs=sum(x["restored"] for x in faults),
            controls_changed=sum(x["changed"] for x in controls),
            controls_damaged=sum(x["control_damaged"] for x in controls),
            repairs_by_type={
                k: sum(x["restored"] for x in faults if x["category"] == k)
                for k in sorted({x["category"] for x in faults})
            },
        )
    save(out / "summary.json", result)
    return result


def run(out, make_call):
    for rep in [1, 2]:
        root = out / f"case_{rep:02}"
        plan, rows, _ = prepare(root, rep)
        from . import repair

        call = make_call(root)
        old, log = refinement.refine(plan, rows, call, rounds=1)
        save(root / "legacy.json", old)
        save(root / "legacy-log.json", log)
        structural, formal = repair.resolve(plan, rows)
        save(root / "structural.json", structural)
        save(root / "formal-log.json", formal)
        final, log = repair.refine(plan, structural, call)
        save(root / "final.json", final)
        save(root / "revision-log.json", log)
    return summarise(out)


def paraphrases(out):
    """Probe the already defined text checks on different phrasing, without an LLM."""
    from .behaviour import assess
    from .planning import validate

    tested = []
    for rep in [1, 2]:
        plan, original, labels = cases(rep)
        idx = validate(original, plan)
        changes = {}
        keys = {
            "date": "message_date",
            "mode": "attendance",
            "person": "message_person",
        }
        for label in labels:
            category = label["category"]
            if category not in keys:
                continue
            bad = label["error"]
            sid = label["subject"]
            event = idx[label["event"]]
            t = DT.fromisoformat(event["start"])
            if category == "date":
                date = t + timedelta(days=int(bad))
                if rep == 1:
                    text = f"The review is set for {date:%d %B} at {date:%H:%M}."
                else:
                    text = f"Let's go through the draft on {date:%A, %d/%m/%Y} at {date:%H:%M}."
            if category == "person":
                who = label["other"] if bad else label["contact"]
                text = (
                    f"Your design review is with {who} alone."
                    if rep == 1
                    else f"{who} will be your sole counterpart at the design discussion."
                )
            if category == "mode":
                if rep == 1:
                    text = (
                        "You must attend in person. I'll bring the draft."
                        if bad
                        else "Please use the video link to go through the draft."
                    )
                else:
                    text = (
                        "Physical presence in Room 12 is mandatory."
                        if bad
                        else "Dial in from wherever you are."
                    )
            changes[sid] = text
        rows = [
            dict(x, text=changes[x["id"]]) if x["id"] in changes else x
            for x in original
        ]
        ledger = assess(rows, plan)["ledger"]
        for label in labels:
            sid = label["subject"]
            if sid not in changes:
                continue
            tested.append(
                dict(
                    history=rep,
                    category=label["category"],
                    error=label["error"],
                    text=changes[sid],
                    outcome=ledger[keys[label["category"]] + "|" + sid],
                )
            )
    table(out / "alternate-wording.csv", tested)
    return tested
