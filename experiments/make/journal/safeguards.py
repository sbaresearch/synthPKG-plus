"""Versioned safeguards for matched generation and text-only refinement."""

import re
from collections import Counter
from datetime import datetime

from .common import save
from .planning import admit_records

MESSAGE_BATCH = 12
VISIT_BATCHES = (24, 8, 4)
_WEEK = re.compile(
    r"\b(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b",
    re.I,
)
_PLATFORM = re.compile(
    r"\b((?i:zoom|webex|google\s+meet|(?:ms\s*|microsoft\s+)teams|skype|jitsi(?:\s+meet)?|gotomeeting|facetime)|Teams|TEAMS)\b"
)


def weekdays(s):
    return Counter(w.lower()[:3] for w in _WEEK.findall(s))


def platforms(s):
    # Avoid interpreting an ordinary plural noun such as "project teams" as a service.
    return Counter(
        "teams" if w.endswith("teams") else "jitsi" if w.startswith("jitsi") else w
        for w in (x.lower() for x in _PLATFORM.findall(" ".join(s.split())))
    )


def conflicts(original, replacement, event, planned):
    """Only approve changes to verifiable cues. Never supply the replacement."""
    reasons = []
    day = datetime.fromisoformat(event["start"]).strftime("%a").lower()
    old, new = map(weekdays, (original, replacement))
    if old != new:
        if sum(new.values()) != 1 or sum(old.values()) > 1 or set(new) != {day}:
            reasons.append("removed or unverified weekday")
    old, new = map(platforms, (original, replacement))
    if old != new:
        sources = set(platforms(planned)) | set(platforms(event["text"]))
        if (
            len(sources) != 1
            or set(new) != sources
            or sum(new.values()) != 1
            or sum(old.values()) > 1
            or event["place"] != "online"
        ):
            reasons.append("removed or unverified platform")
    return reasons


def linked_batches(rows, plan, month, data, prompt, call):
    """Partition requests by meeting. Never copy missing visits from the calendar."""
    kind = data["kind"]
    visit = kind == "visit"
    field = "sites" if visit else "shared"
    targets = list(data[field])
    remaining = list(targets)
    log = []
    for attempt, size in enumerate(VISIT_BATCHES if visit else (MESSAGE_BATCH,)):
        if not remaining:
            break
        wanted = list(remaining)
        for offset in range(0, len(wanted), size):
            ids = wanted[offset : offset + size]
            batch = offset // size
            name = f"{month}-{kind}-{attempt}-batch-{batch}"
            context = [r for r in data["earlier"] if r["id"] in ids]
            if {r["id"] for r in context} != set(ids):
                raise ValueError("Incomplete meeting context")
            payload = dict(data, earlier=context)
            payload[field] = ids if visit else {i: data[field][i] for i in ids}
            payload["plan"] = dict(
                data["plan"],
                commitments=[x for x in data["plan"]["commitments"] if x["id"] in ids],
            )
            text = prompt.replace(
                " Include an invitation for review during January.", ""
            )
            text += (
                " Return one visit for each listed physical meeting. Use only the listed IDs as about."
                if visit
                else " Include an invitation for each listed meeting. An optional reminder is additional. Only the listed meetings are in this batch."
            )
            if attempt:
                text += " These visits were missing in a previous response. Return only these visits."
            response = call(name, text, payload)["records"]
            reject = []
            subset = []
            for item in response:
                if (
                    not isinstance(item, dict)
                    or item.get("about") not in ids
                    or not isinstance(item.get("id"), str)
                ):
                    reject.append(
                        dict(
                            id=item.get("id") if isinstance(item, dict) else None,
                            reason="Not an identified record in the batch",
                        )
                    )
                    continue
                subset.append(
                    dict(item, id=f"{kind[0]}b{attempt}_{batch}_" + item["id"])
                )
            admitted = admit_records(rows, subset, plan, kind, month, reject)
            accepted = []
            for r in admitted:
                if visit and r["about"] not in remaining:
                    reject.append(dict(id=r["id"], reason="Duplicate visit"))
                    continue
                accepted.append(r)
                if r["about"] in remaining:
                    remaining.remove(r["about"])
            rows.extend(accepted)
            log.append(
                dict(
                    attempt=attempt,
                    batch=batch,
                    requested=ids,
                    returned=len(response),
                    accepted=[r["id"] for r in accepted],
                    covered=sorted({r["about"] for r in accepted}),
                    missing=[i for i in ids if i in remaining],
                    rejected=reject,
                )
            )
            if reject and hasattr(call, "root"):
                save(call.root / "exclusions" / (name + ".json"), reject)
    result = dict(
        kind=kind, month=month, targets=targets, attempts=log, unresolved=remaining
    )
    if hasattr(call, "root"):
        save(call.root / "coverage-log" / f"{month}-{kind}.json", result)
    return result
