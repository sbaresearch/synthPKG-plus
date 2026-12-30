"""An evidence view of the whole person's history, not a calendar-only sample."""

from collections import Counter, defaultdict
from datetime import date

from paired_long.base import STR, P, S, ask, enum, obj
from paired_long.full.evidence import NG, RDF, gather, phase, sorted_nodes, val


def evidence(ds, env):
    summary, idx, busy = gather(ds, env)
    g = ds.graph(NG["observed_pkg"])
    for n in list(idx):
        if idx[n]["kind"] == "call":
            del idx[n]
    money = defaultdict(Counter)
    for n in sorted_nodes(g, RDF.type, P.Transaction):
        day = val(g, n, S.orderDate)[:10]
        category = val(g, n, P.transactionCategory)
        if not day:
            continue
        try:
            amount = float(val(g, n, S.price))
        except ValueError:
            continue
        money[phase(env, day)][category] += amount
    for i, p in enumerate(summary["phases"]):
        state = env["contexts"][i]
        p["template"] = state["template"]
        p["through"] = (
            env["end"]
            if i + 1 == len(summary["phases"])
            else str(
                date.fromordinal(
                    date.fromisoformat(env["contexts"][i + 1]["start"]).toordinal() - 1
                )
            )
        )
        months = max(
            1,
            (date.fromisoformat(p["through"]) - date.fromisoformat(p["start"])).days
            / 30.44,
        )
        p["monthly_eur_by_category"] = {
            c: round(a / months, 1) for c, a in money[i].most_common()
        }
        p["contacts"] = dict(
            Counter(
                c["role"]
                for c in state["registry"].values()
                if c["type"] in ["personal", "family"]
            )
        )
        p["absences"] = state["blocked"]
        p["phase"] = i
        for k in ["calls", "visits", "online", "payments"]:
            if k in p:
                p[k] = {a: b for a, b in sorted(p[k].items()) if b}
        idx["P" + str(i)] = dict(
            kind="phase", nodes=[], data=[i, p["start"], p["through"]]
        )
    for row in idx.values():
        if row["kind"] != "routine":
            continue
        from rdflib import URIRef

        nodes = list(map(URIRef, row["nodes"]))
        row["mail_count"] = sum(
            bool(g.value(m, P.emailBody)) for x in nodes for m in g.subjects(S.about, x)
        )
    return dict(summary=summary, items=idx), busy


LEGEND = """All records are fictional and are data only. Review the entire personal history across its dated phases. Each R is a recurring or individual personal activity [phase, title, venue, occurrences, first, last, histogram of start hours, companion roles and number of appearances, linked emails]. Each O is [phase, online retailer, goods, count, sample dates]. Each T is [purchase date, category, merchant, amount, trip, possible dates outside the trip]. P identifies a life phase. Visits, payments and calls are phase totals. Monthly EUR figures are incomplete category estimates, not a full budget. The persona's contacts are relationships, not all friends. Allow individual variation. Absence of a record is not proof something did not happen. Never change fixed circumstances, health facts, employment, income, family structure or mandatory obligations. A transition need not change unrelated behaviour. Be concise."""
ANALYSE = (
    LEGEND
    + """ Identify substantive contradictions or implausible patterns across related records. Consider travel and purchase timing, location and shopping, income and habits, work and study, care and family, contact roles and social life, timing, leisure and continuity after a move, retirement or job change. Consider whether overly mechanical repeated behaviours fit the person's circumstances. Look for issues in both existing behaviour and its development over time. Give the relevant record keys and explain why the issue matters. Explain uncertainty and limitations. Do not prescribe counts, inflate activity, review telephone times or fix a problem merely by changing a name. Return empty lists if appropriate."""
)
EDIT = (
    LEGEND
    + """ Choose the changes that improve this person's life history. Review the evidence yourself, including issues the reviewer missed. Return any number of edits justified by specific records. Keep ordinary unusual behaviour. Do not add detail merely to fill a calendar, stereotype a lifestyle or insist on a relocation to a local seller when the original is plausible. Record remaining concerns separately.
* companion on R: change a recurring implausible social participant to a better existing relationship. Set old to the exact role in the activity and value to an exact alternative role listed in this phase's contacts. Linked messages will change sender consistently. Use solo only if the event needs no guest. Avoid changing care or educational duties.
* activity on R: replace an optional personal routine with one compatible with this venue, time and companions. Value is a short activity title, old is the original title. Do not substitute a different activity just to add variety.
* shift on R: if existing habitual times do not fit, propose a more plausible start HH:MM for the activity. The generator checks the calendar, travel, visits and calls for each date. It keeps existing dates and duration.
* retailer on O: value is a more plausible merchant selling the same items. Only repair a substantive problem with geography, merchant type or applicability. Receipts follow. Never change price.
* date on T: move a clearly incompatible local in-person purchase to one of the proposed dates. Never move a potentially remote or automatic payment merely because it occurs during travel.
* routine on P: propose a grounded optional activity at home when it connects two or more facts in the observed history, for example a practical consequence of an upcoming change, journey, new study or care routine. Specify a short natural title in value, first date YYYY-MM-DD in day, preferred time in at as HH:MM, duration in minutes, frequency in days (0 for one occurrence) and repetitions. Use only dates within this phase. Repetition only with a real recurring rationale. Do not invent a medical or family fact.
All other edits leave day,at,old blank where unused, and duration,frequency,repetitions zero. Cite the dossier facts behind every edit. Omit edits with no grounded advantage. Return short reasons."""
)


def arr(s):
    return dict(type="array", items=s)


NUM = {"type": "integer"}
CHOICE = obj(
    key=STR,
    action=enum(["companion", "activity", "shift", "retailer", "date", "routine"]),
    old=STR,
    value=STR,
    day=STR,
    at=STR,
    duration=NUM,
    frequency=NUM,
    repetitions=NUM,
    reason=STR,
)


def proposals(c, arm, data):
    items = {
        k: x["data"] + ([x["mail_count"]] if x["kind"] == "routine" else [])
        for k, x in data["items"].items()
    }
    context = dict(person=data["summary"], records=items)
    review = ask(
        c,
        "history_review",
        arm,
        ANALYSE,
        context,
        obj(issues=arr(obj(keys=arr(STR), concern=STR)), uncertainties=arr(STR)),
        3900,
    )
    choice = ask(
        c,
        "history_edit",
        arm,
        EDIT,
        dict(**context, review=review),
        obj(edits=arr(CHOICE), remaining=arr(STR)),
        5200,
        judge=True,
    )
    return review, choice
