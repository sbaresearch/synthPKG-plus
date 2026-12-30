"""Lossless keys for native calendar activities and their linked follow-ups."""

from collections import Counter, defaultdict

from privpkg.generator.main import _KeepBNodeLabels
from rdflib import Dataset

from paired_long.base import ID, NG, ROOT, P, S, ctx_for, read, save


def graph(root):
    d = Dataset()
    d.parse(root / "history.nq", format="nquads", bnode_context=_KeepBNodeLabels())
    return d


def quarter(s):
    return s[:4] + "-Q" + str((int(s[5:7]) - 1) // 3 + 1)


def extract(arm):
    folder = ROOT / arm / ID
    env = read(ROOT / "environment.json")
    ds = graph(folder)
    g = ds.graph(NG["observed_pkg"])
    ann = ds.graph(NG["benchmark_annotations"])

    def v(n, key):
        return str(g.value(n, key) or "")

    meetings = []
    mail = []
    seen = {}
    busy = defaultdict(list)
    travel = defaultdict(list)
    for n in sorted(
        set(g.subjects(P.meetingMode)), key=lambda n: (v(n, S.startDate), str(n))
    ):
        when = v(n, S.startDate)
        if not when:
            continue
        i = ctx_for(env, when, len(env["contexts"]) - 1)
        phase = env["contexts"][i]
        inverse = {p["uri"]: k for k, p in phase["registry"].items()}
        contact = v(n, S.organizer)
        mid = "e" + str(len(meetings) + 1)
        location = g.value(n, S.location)
        item = dict(
            id=mid,
            iri=str(n),
            start=when,
            end=v(n, S.endDate),
            subject=v(n, S.name),
            category=v(n, P.eventCategory),
            participant=inverse.get(contact, ""),
            mode=v(n, P.meetingMode),
            site=v(location, S.name) if location else v(n, P.meetingPlatform),
            phase=i,
            recurring=v(n, P.isRecurring) == "true",
            annotated=any(ann.subjects(P.mentionSource, n)),
        )
        meetings.append(item)
        seen[str(n)] = item
        busy[when[:10]].append([when, item["end"], mid])
        for z in sorted(set(g.subjects(S.about, n)), key=str):
            if (z, P.emailBody, None) not in g or item["category"] != "work":
                continue
            assert v(z, S.sender) == contact and item["participant"], (
                str(n),
                contact,
                v(z, S.sender),
                item["participant"],
            )
            mail.append(
                dict(
                    id="m" + str(len(mail) + 1),
                    iri=str(z),
                    meeting=mid,
                    sent=v(z, S.dateCreated),
                    subject=v(z, S.name),
                    body=v(z, P.emailBody),
                    annotated=any(ann.subjects(P.mentionSource, z)),
                )
            )
    for n in set(g.subjects(P.visitPurpose)):
        start = v(n, S.startDate)
        end = v(n, S.endDate)
        why = v(n, P.visitPurpose)
        if start and end and why != "scheduled_activity":
            busy[start[:10]].append([start, end, why])
        if why == "commute_arrive":
            travel[start[:10]].append(start[11:16])
    for n in set(g.subjects(S.medicalSpecialty)):
        if v(n, S.startDate) and v(n, S.endDate):
            busy[v(n, S.startDate)[:10]].append(
                [v(n, S.startDate), v(n, S.endDate), "medical"]
            )
    summary = {}
    for q in sorted(set(quarter(x["start"]) for x in meetings)):
        r = [x for x in meetings if quarter(x["start"]) == q]
        summary[q] = dict(
            work=Counter(x["mode"] for x in r if x["category"] == "work"),
            office_days=sum(quarter(d) == q for d in travel),
            school=Counter(
                x["site"] for x in r if "school drop" in x["subject"].lower()
            ),
            most_frequent=Counter(x["subject"] for x in r).most_common(4),
        )
    view = dict(
        events=meetings,
        mail=mail,
        busy={k: sorted(v) for k, v in busy.items()},
        travel=travel,
        summary=summary,
    )
    save(folder / "view.json", view)
    print(
        arm,
        "events",
        len(meetings),
        "follow-ups",
        len(mail),
        "annotated",
        sum(x["annotated"] for x in mail),
        flush=True,
    )
    if arm == "LLM":
        proposals = read(ROOT / "plans.json")
        outcomes = []
        for i, k in enumerate(sorted(proposals)):
            until = (
                env["contexts"][i + 1]["start"]
                if i < len(env["contexts"]) - 1
                else "9999"
            )
            for row in proposals[k]:
                if row["start"] >= until:
                    continue
                suffix = f"_event_plan_{row['uid']}_from_{k}"
                found = next((x for x in meetings if x["iri"].endswith(suffix)), None)
                outcomes.append(
                    dict(
                        **row,
                        accepted=bool(found),
                        actual=found["start"] if found else None,
                    )
                )
        save(folder / "placement.json", outcomes)
        print("calendar", len(outcomes), sum(r["accepted"] for r in outcomes))
    return view


if __name__ == "__main__":
    import sys

    for arm in sys.argv[1:]:
        extract(arm)
