"""Re-read serialised snapshots. Derive event and revision evidence from their RDF."""

import re
from collections import Counter, defaultdict
from datetime import date

from rdflib import URIRef

from paired_long.base import P, S, read, save


def cadence(rows, env):
    by_period = defaultdict(list)
    by_title = Counter()
    unexpected = []
    for x in rows:
        if x["category"] not in ("work", "education") or not x["recurring"]:
            continue
        phase = env["contexts"][x["phase"]]
        d = date.fromisoformat(x["start"][:10])
        routine = [
            r
            for r in phase["work_routines"]
            if r["title"] == re.sub(r"\s+\([^)]+\)$", "", x["subject"])
        ]
        if not routine:
            continue
        # Some templates explicitly repeat a title on several weekdays.
        spec = routine[0]
        if spec["frequency"] == "monthly":
            key = str(d)[:7]
        elif spec["frequency"] == "weekly":
            key = str(d.isocalendar()[:2])
        elif spec["frequency"] == "biweekly":
            anchor = date.fromisoformat(env["contexts"][0]["start"])
            key = str((d - anchor).days // 14)
        else:
            raise ValueError(spec["frequency"])
        names = sorted({r.get("day_of_week", -1) for r in routine})
        by_period[(phase["employer"], spec["title"], key, len(names))].append(x["id"])
        by_title[spec["title"]] += 1
        if spec["frequency"] != "monthly" and d.weekday() not in names:
            unexpected.append(x["id"])
    return dict(
        occurrences=by_title,
        excess=sum(max(0, len(ids) - k[3]) for k, ids in by_period.items()),
        excess_cases=[
            dict(series=k[1], period=k[2], events=ids)
            for k, ids in by_period.items()
            if len(ids) > k[3]
        ],
        off_weekday=unexpected,
    )


def snapshot(g, ann, view, env, folder, version):
    data = []
    calendar = defaultdict(list)
    roles = Counter()
    missing = []
    conflicts = []
    named = 0
    school_staff = []
    for item in view["events"]:
        n = URIRef(item["iri"])
        subject = str(g.value(n, S.name))
        when = str(g.value(n, S.startDate))
        end = str(g.value(n, S.endDate))
        assert (
            subject == item["subject"]
            and when[:10] == item["start"][:10]
            and str(g.value(n, P.meetingMode)) == item["mode"]
        )
        org = g.value(n, S.organizer)
        x = dict(item, start=when, end=end)
        if item["category"] in ("work", "education"):
            if org is None:
                missing.append(item["id"])
            else:
                named += 1
                roster = env["contexts"][x["phase"]]["registry"]
                candidate = next(
                    (k for k, t in roster.items() if str(org) == t["uri"]), None
                )
                if candidate is None or (n, S.attendee, org) not in g:
                    raise ValueError(f"No active counterpart {n} {org}")
                x["participant"] = candidate
                role = str(g.value(org, P.contactRole))
                if role != roster[candidate]["role"]:
                    raise ValueError(f"Unexpected contact {role} {roster[candidate]}")
                x["relationship"] = role
                roles[role] += 1
                if x["category"] == "work" and re.search(
                    r"(?i)school (?:administrator|secretary|principal|staff|teacher)",
                    role,
                ):
                    school_staff.append(x["id"])
        calendar[when[:10]].append(x)
        data.append(x)
    for day, rows in calendar.items():
        rows.sort(key=lambda t: t["start"])
        for i, x in enumerate(rows):
            for y in rows[i + 1 :]:
                if y["start"] < x["end"]:
                    conflicts.append([x["id"], y["id"]])
    for m in view["mail"]:
        n = URIRef(m["iri"])
        meeting = g.value(n, S.about)
        sender = g.value(n, S.sender)
        assert sender == g.value(meeting, S.organizer)
        for mention in ann.subjects(P.mentionSource, n):
            if (mention, P.mentionField, P.senderName) in ann:
                assert ann.value(mention, P.mentionsEntity) == sender and str(
                    ann.value(mention, P.surfaceForm)
                ) == str(g.value(n, P.senderName))
    stats = dict(
        events=len(data),
        professional_with_organizer=named,
        without_organizer=missing,
        overlaps=conflicts,
        roles=roles,
        school_staff=school_staff,
        recurrence=cadence(data, env),
    )
    save(folder / ("events-" + version + ".json"), data)
    return stats


def extract_changes(folder, env, view):
    before, after = (
        [*read(folder / ("events-" + k + ".json"))] for k in ("before", "after")
    )
    changes = read(folder / "calendar-applied.json")
    approved = {eid for ch in changes if ch["applied"] for eid in ch["events"]}
    details = []
    changed = set()
    for x, y in zip(before, after, strict=True):
        assert x["id"] == y["id"]
        if x == y:
            continue
        changed.add(x["id"])
        details.append(
            dict(
                id=x["id"],
                topic=x["subject"],
                date=x["start"][:10],
                phase=x["phase"],
                before=[x["participant"], x["relationship"], x["start"][11:16]],
                after=[y["participant"], y["relationship"], y["start"][11:16]],
            )
        )
    if changed != approved:
        raise ValueError("Edited event scope mismatch")
    save(folder / "changes.json", details)
