"""Calendar–communication task. The raw systems' links never enter extraction or review."""

from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
import random
import re
from rdflib import Graph, Namespace, Literal, RDF
from rdflib.namespace import FOAF
from privpkg.namespaces import SCHEMA as S
from .common import HERE, read, save, table

EX = Namespace("urn:calendar-audit:")
QUERY = (HERE / "meeting-evidence.rq").read_text()
FIELDS = ["time", "place_channel", "people"]
OPTIONS = {"agree", "conflict", "unknown"}


def mentions(text, sent):
    """High-precision subset. Abstain on ambiguous weekday or numeric formats."""
    result = set()
    for year, month, day in re.findall(r"\b(20\d\d)-(\d\d)-(\d\d)\b", text):
        try:
            result.add(date(int(year), int(month), int(day)))
        except ValueError:
            continue
    for word, offset in [
        ("today", 0),
        ("tonight", 0),
        ("tomorrow", 1),
        ("yesterday", -1),
    ]:
        if re.search(r"\b" + word + r"\b", text, re.I):
            result.add(sent + timedelta(days=offset))
    for day in re.findall(
        r"\bMarch\s+([0-3]?\d)(?:st|nd|rd|th)?\b(?!,?\s+\d{4})", text, re.I
    ):
        if 1 <= int(day) <= 31:
            result.add(date(sent.year, 3, int(day)))
    return sorted(result)


def extract(events, messages):
    g = Graph()
    people = sorted({p for e in events for p in e["participants"] if p})
    ids = {p: EX["person" + str(i)] for i, p in enumerate(people)}
    for e in events:
        n = EX[e["id"]]
        g.add((n, RDF.type, S.Event))
        g.add((n, S.identifier, Literal(e["id"])))
        g.add((n, S.startDate, Literal(e["start"])))
        for p in e["participants"]:
            if p:
                g.add((n, S.attendee, ids[p]))
    for m in messages:
        if m["contact"] not in ids:
            continue
        n = EX[m["id"]]
        g.add((n, RDF.type, EX.Communication))
        g.add((n, S.identifier, Literal(m["id"])))
        g.add((n, EX.contact, ids[m["contact"]]))
        for day in mentions(m["text"], date.fromisoformat(m["date"])):
            g.add((n, EX.mentionedDay, Literal(day)))
    for p in people:
        counts = Counter(e["start"][:10] for e in events if p in e["participants"])
        for day, count in counts.items():
            rows = list(
                g.query(
                    QUERY,
                    initBindings={
                        "contact": ids[p],
                        "day": Literal(date.fromisoformat(day)),
                    },
                )
            )
            if count != 1:
                if rows:
                    raise ValueError("Ambiguous event returned")
                yield dict(person=p, day=day, ambiguous=True)
            else:
                if not rows:
                    raise ValueError("Unique event not returned")
                yield dict(
                    person=p,
                    day=day,
                    event=str(rows[0][0]),
                    ambiguous=False,
                    messages=sorted(str(row[1]) for row in rows if row[1]),
                )


def prepare(root):
    db = read(root / "normalized.json")
    # Human-visible labels only. No generator-specific URI or structured about link.
    cases, keys, forms, results, stats = {}, {}, [], [], []
    labels = {}
    for h in db:
        if h.startswith("S"):
            g = Graph().parse(root / h / "observed_pkg.ttl")
            for pred in (S.name, FOAF.name):
                labels.update({str(x): str(y) for x, y in g.subject_objects(pred)})

    def pretty(x):
        return labels.get(x, x if not x.startswith("http") else "unspecified")

    for item in csv.DictReader((root / "coordinator-key.csv").open()):
        h, case = item["history"], item["case"]
        start = date.fromisoformat(item["start"])

        def inside(stamp):
            return 0 <= (date.fromisoformat(stamp[:10]) - start).days < 3

        events, messages, keys[case] = [], [], {}
        for e in db[h]["events"]:
            if not inside(e["start"]) or not e["participants"]:
                continue
            eid = f"E{len(events) + 1:02d}"
            keys[case][eid] = e["id"]
            events.append(
                dict(
                    id=eid,
                    start=e["start"],
                    end=e["end"],
                    title=e["title"],
                    description=e["description"],
                    location=pretty(e["location"]),
                    mode=e["mode"],
                    participants=[pretty(p) for p in e["participants"]],
                )
            )
        for m in db[h]["sessions"]:
            if not inside(m["date"]):
                continue
            mid = f"M{len(messages) + 1:03d}"
            keys[case][mid] = m["id"]
            messages.append(
                dict(
                    id=mid, date=m["date"], contact=pretty(m["contact"]), text=m["text"]
                )
            )
            forms.append(
                dict(
                    case=case,
                    message=mid,
                    linked_events="",
                    **dict.fromkeys(FIELDS, ""),
                    reason="",
                )
            )
        cases[case] = dict(events=events, messages=messages)
        extracted = list(extract(events, messages))
        results.extend(dict(case=case, **r) for r in extracted)
        stats.append(
            dict(
                case=case,
                history=h,
                shared_events=len(events),
                communications=len(messages),
                unique=sum(not r["ambiguous"] for r in extracted),
                ambiguous=sum(r["ambiguous"] for r in extracted),
                nonempty=sum(bool(r.get("messages")) for r in extracted),
            )
        )
    save(root / "case-records.json", cases)
    save(root / "private-id-map.json", keys)
    save(root / "query-results.json", results)
    table(root / "link-coverage.csv", stats)
    for i, who in enumerate("AB"):
        random.Random(147 + i).shuffle(forms)
        table(root / f"links-{who}.csv", forms)
    print("Independent review required. Query coverage by source")
    for code in ("S", "PC"):
        print(
            code,
            {
                k: sum(r[k] for r in stats if r["history"].startswith(code))
                for k in list(stats[0])[2:]
            },
        )


def score(root, first, second):
    cases = read(root / "case-records.json")

    def parse(path):
        rows = {}
        for row in csv.DictReader(path.open()):
            case, mid = row["case"], row["message"]
            if (case, mid) in rows:
                raise ValueError("Duplicate rating")
            links = row["linked_events"].split()
            if links != sorted(set(links)):
                raise ValueError("List each event once, in identifier order")
            if not links or not (
                links in (["none"], ["uncertain"])
                or set(links) <= {e["id"] for e in cases[case]["events"]}
            ):
                raise ValueError(f"Check linked_events in {case} {mid}")
            fields = tuple(tuple(row[f].split()) for f in FIELDS)
            if any(len(v) != len(links) or set(v) - OPTIONS for v in fields) or (
                links != ["none"] and not row["reason"].strip()
            ):
                raise ValueError(
                    "Provide a reason and agree/conflict/unknown for all three fields"
                )
            rows[case, mid] = (links, fields)
        if set(rows) != {(c, m["id"]) for c, d in cases.items() for m in d["messages"]}:
            raise ValueError("Incomplete case coverage")
        return rows

    if first.samefile(second):
        raise ValueError("Supply two independent reviews")
    a, b = parse(first), parse(second)
    audit = {}
    for case, d in cases.items():
        stats = Counter()
        for m in d["messages"]:
            k = case, m["id"]
            x, y = a[k], b[k]
            if x[0] != y[0] or x[0] == ["uncertain"]:
                stats["unresolved"] += 1
            elif x[0] == ["none"]:
                stats["unlinked"] += 1
            else:
                stats["linked"] += len(x[0])
                for field, vs, ws in zip(FIELDS, x[1], y[1]):
                    for v, w in zip(vs, ws, strict=True):
                        stats[field + "_" + (v if v == w else "unresolved")] += 1
        stats["confirmed_entries"] = len(
            {
                e
                for m in d["messages"]
                for k in [(case, m["id"])]
                if a[k][0] == b[k][0]
                for e in a[k][0]
                if e.startswith("E")
            }
        )
        audit[case] = stats
    for q in read(root / "query-results.json"):
        case = q["case"]
        if q["ambiguous"]:
            audit[case]["cq_ambiguous"] += 1
            continue
        keys = [
            (case, m["id"])
            for m in cases[case]["messages"]
            if m["contact"] == q["person"]
        ]
        if any(a[k][0] != b[k][0] or a[k][0] == ["uncertain"] for k in keys):
            audit[case]["cq_unresolved"] += 1
            continue
        gold = sorted(k[1] for k in keys if q["event"] in a[k][0])
        if not gold:
            audit[case]["cq_without_confirmed_link"] += 1
            continue
        audit[case]["cq_assessed"] += 1
        audit[case]["cq_exact"] += int(gold == q["messages"])
    save(root / "human-link-results.json", audit)
    by_source = defaultdict(Counter)
    for item in csv.DictReader((root / "coordinator-key.csv").open()):
        by_source[item["history"].rstrip("123")].update(audit[item["case"]])
    save(root / "link-summary.json", by_source)
