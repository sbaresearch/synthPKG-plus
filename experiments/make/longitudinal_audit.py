"""Audit the exported quads against scenario inputs without invoking the planner."""

import argparse
import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from longitudinal_design import folders, variants
from privpkg.generator.contacts import role_kind
from privpkg.generator.main import _KeepBNodeLabels
from privpkg.namespaces import (
    DATA_ROOT,
    LLMP,
    SOSA,
)
from privpkg.namespaces import NAMED_GRAPHS as NG
from privpkg.namespaces import PRIVPKG as P
from privpkg.namespaces import SCHEMA as S
from rdflib import RDF, Dataset, Namespace, URIRef
from rdflib.namespace import FOAF

THREAD = Namespace("http://rdfs.org/sioc/ns#").Thread
TYPES = {
    S.Event: "calendar",
    THREAD: "threads",
    P.CallEvent: "calls",
    P.LocationVisit: "visits",
    P.Transaction: "transactions",
    P.UtilityBill: "bills",
    S.Order: "orders",
    P.Trip: "trips",
    SOSA.Observation: "observations",
    S.DigitalDocument: "documents",
}
DATE_PROPS = (
    S.startDate,
    S.orderDate,
    S.dateCreated,
    S.dateModified,
    P.resultDate,
    SOSA.resultTime,
)


def day(v):
    return str(v)[:10]


def stamp(g, n):
    return next(
        (day(v) for pred in DATE_PROPS if (v := g.value(n, pred)) is not None), None
    )


def in_force(g, r, d):
    return bool(
        r
        and day(g.value(r, S.startDate))
        <= d
        <= day(g.value(r, S.endDate) or "9999-12-31")
    )


def audit(ds, spec, steps):
    g = ds.graph(NG["observed_pkg"])
    t = ds.graph(NG["private_truth"])
    a = ds.graph(NG["benchmark_annotations"])
    b = ds.graph(NG["background_kg"])
    (me,) = g.subjects(RDF.type, LLMP.LLMPersona)
    checks = Counter()
    errors = defaultdict(list)

    def check(label, success, n):
        checks[label] += 1
        if not success:
            errors[label].append(str(n).split("/")[-1])

    counts = Counter()
    windows = [defaultdict(list) for _ in spec["contexts"]]
    timed = []
    boundaries = [e[0] for e in spec["changes"]]
    begin, end = spec["start"], spec["end"]
    after = str(date.fromisoformat(end) + date.resolution)
    month_count = (int(end[:4]) - int(begin[:4])) * 12 + int(end[5:7]) - int(begin[5:7]) + 1

    def index(d):
        return sum(d >= v for v in boundaries)

    def ctx(d):
        return spec["contexts"][min(index(d), steps)]

    def val(n, p):
        return str(g.value(n, p) or "")

    def name(n):
        return (val(n, S.name) or val(n, FOAF.name)) if n else ""

    def locality(r):
        return val(r, S.addressLocality) if r else ""

    def employer(r):
        return name(g.value(r, S.worksFor)) if r else ""

    def add(d, k, x):
        windows[index(d)][k].append(x)

    contacts = {c: role_kind(str(v)) for c, v in g.subject_objects(P.contactRole)}
    phases = list(g.subjects(RDF.type, P.LifePhase))
    check("phase_count", len(phases) == steps + 1, me)
    for n in phases:
        d = day(g.value(n, S.startDate))
        cp = ctx(d)
        j = index(d)
        src = list(g.objects(n, P.sourcePeriod))
        finish = day(g.value(n, S.endDate))
        check(
            "phase_dates",
            d == cp["start"]
            and finish
            == (
                str(date.fromisoformat(boundaries[j]) - date.resolution)
                if j < steps
                else end
            ),
            n,
        )
        check(
            "phase_sources",
            len(src) == 2
            and all(in_force(g, r, d) and in_force(g, r, finish) for r in src)
            and any(locality(r) == cp["home"] for r in src)
            and any(
                employer(r) == cp["employer"]
                if cp["employer"]
                else (
                    r,
                    RDF.type,
                    P.RetirementPeriod
                    if cp["template"] == "retiree"
                    else P.EducationPhase,
                )
                in g
                for r in src
            ),
            n,
        )
    truth = {
        (day(t.value(n, P.lifeEventDate)), str(t.value(n, P.kind)))
        for n in t.subjects(RDF.type, P.Transition)
    }
    check(
        "transition_set", truth == {(d, k) for d, k, _ in spec["changes"][:steps]}, me
    )
    for n in t.subjects(RDF.type, P.Transition):
        r = t.value(n, P.affectedPeriod)
        check(
            "transition_target",
            r is not None
            and day(g.value(r, S.startDate)) == day(t.value(n, P.lifeEventDate)),
            n,
        )
    for s, pr, o in g:
        if isinstance(o, URIRef) and str(o).startswith(DATA_ROOT):
            check("reference_resolves", (o, None, None) in g or (o, None, None) in b, s)
    for n, target in a.subject_objects(P.mentionSource):
        check(
            "mention_source", (target, None, None) in g or (target, None, None) in t, n
        )
    for n in set(g.subjects(S.addressLocality)):
        check("one_locality", len(set(g.objects(n, S.addressLocality))) == 1, n)
    for n in set(g.subjects(RDF.type, S.Place)):
        check("one_place_name", len(set(g.objects(n, S.name))) <= 1, n)
    rows = {}
    months = defaultdict(set)
    for typ, kind in TYPES.items():
        for n in g.subjects(RDF.type, typ):
            d = stamp(g, n)
            if not d:
                counts["undated_" + kind] += 1
                continue
            check("record_in_window", begin <= d <= end, n)
            cp = ctx(d)
            tag = kind
            if typ == S.Event and val(n, P.kind) == "commute":
                tag = "derived_commutes"
            counts[tag] += 1
            if tag not in ("observations", "derived_commutes"):
                months[tag].add(d[:7])
            # Compare entire outgoing records with stable identities through the cutoff.
            if boundaries and d < boundaries[-1]:
                rows[str(n)] = (
                    d,
                    hashlib.sha256(
                        repr(
                            sorted(
                                (str(key), obj.n3())
                                for key, obj in g.predicate_objects(n)
                            )
                        ).encode()
                    ).hexdigest(),
                )
            if typ == S.Event:
                if tag == "derived_commutes":
                    r = g.value(n, P.period)
                    home = g.value(n, P.atHome)
                    visit = g.value(n, S.subjectOf)
                    check(
                        "commute_home",
                        in_force(g, home, d) and locality(home) == cp["home"],
                        n,
                    )
                    check(
                        "commute_destination",
                        in_force(g, r, d)
                        and (
                            employer(r) == cp["employer"]
                            if cp["employer"]
                            else cp["template"] == "student"
                            and (r, RDF.type, P.EducationPhase) in g
                        )
                        and g.value(r, S.location) == g.value(n, S.location),
                        n,
                    )
                    check(
                        "commute_arrival",
                        visit is not None
                        and day(g.value(visit, S.startDate)) == d
                        and g.value(visit, P.visitedPlace) == g.value(n, S.location),
                        n,
                    )
                    add(d, "commute_days", d)
                    continue
                category = val(n, P.eventCategory)
                mode = val(n, P.meetingMode)
                if (n, S.medicalSpecialty, None) in g:
                    counts["medical"] += 1
                if mode:
                    add(d, category, name(n))
                    counts["scheduled"] += 1
                    left, right = val(n, S.startDate), val(n, S.endDate)
                    timed.append((left, right, str(n)))
                    if category in ("work", "education"):
                        r = g.value(
                            n, P.underRole if category == "work" else P.duringStudy
                        )
                        check(
                            "meeting_period",
                            in_force(g, r, d)
                            and (
                                bool(cp["employer"]) and employer(r) == cp["employer"]
                                if category == "work"
                                else cp["template"] == "student"
                                and (r, RDF.type, P.EducationPhase) in g
                            ),
                            n,
                        )
                        if mode == "in_person" and category == "work":
                            site = g.value(n, S.location)
                            if val(site, P.placeType) == "workplace":
                                check(
                                    "meeting_workplace", name(site) == cp["employer"], n
                                )
                        if category == "work":
                            add(d, "work_" + mode, d)
                            for c in set(g.objects(n, S.attendee)) - {me}:
                                add(d, "work_contacts", str(c))
                                if any(
                                    k in ("job_change", "start_job") and when <= d
                                    for when, k, _ in spec["changes"][:steps]
                                ):
                                    check(
                                        "new_team_attendee",
                                        name(g.value(c, S.affiliation))
                                        == cp["employer"],
                                        n,
                                    )
                    if mode == "in_person":
                        vs = [
                            v
                            for v in g.subjects(S.about, n)
                            if (v, RDF.type, P.LocationVisit) in g
                        ]
                        check(
                            "in_person_visit",
                            len(vs) == 1
                            and g.value(n, S.location) is not None
                            and g.value(vs[0], P.visitedPlace) == g.value(n, S.location)
                            and val(vs[0], S.startDate) == left
                            and val(vs[0], S.endDate) == right,
                            n,
                        )
                    if category == "personal":
                        for c in set(g.objects(n, S.attendee)) - {me}:
                            add(d, "personal_contacts", str(c))
                        if name(n) == "School Drop-off":
                            add(d, "school", name(g.value(n, S.location)))
            elif typ == P.Transaction:
                cat = val(n, P.transactionCategory)
                if cat in ("salary", "pension", "scholarship"):
                    r = g.value(n, P.period)
                    target = (
                        "scholarship"
                        if cp["template"] == "student"
                        else "pension"
                        if cp["template"] == "retiree"
                        else "salary"
                    )
                    check(
                        "income",
                        cat == target
                        and in_force(g, r, d)
                        and g.value(n, S.recipient) == me
                        and g.value(n, S.sender) == g.value(r, P.agent)
                        and (
                            cat != "salary"
                            or name(g.value(n, S.sender)) == cp["employer"]
                        ),
                        n,
                    )
                    add(d, cat, float(g.value(n, S.price)))
                    add(d, "income_months", d[:7])
                    add(d, "income_examples", [d, name(n), float(g.value(n, S.price))])
                elif (n, P.incomeTransaction, None) not in g:
                    add(d, "spending", float(g.value(n, S.price)))
                    if cat in ("dining", "cafe", "books", "entertainment", "grocery"):
                        add(d, "basket", float(g.value(n, S.price)))
            elif typ == P.UtilityBill:
                cat = val(n, P.utilityCategory)
                check("bill_dwelling", locality(g.value(n, S.about)) == cp["home"], n)
                if cat in ("rent", "housing_costs"):
                    check(
                        "tenure",
                        cat == ("housing_costs" if cp["tenure"] == "owned" else "rent"),
                        n,
                    )
                    add(d, "housing_months", d[:7])
                    add(d, cat, float(g.value(n, S.price)))
            elif typ == P.LocationVisit:
                place = g.value(n, P.visitedPlace)
                if "_visit_pay_" in str(n) and locality(place):
                    check("local_shopping", locality(place) == cp["home"], n)
                    add(d, "local_shopping", locality(place))
                if val(n, P.visitPurpose) == "commute_arrive":
                    add(d, "arrival", d)
                    check(
                        "arrival_when_active",
                        cp["template"] != "retiree" and cp["work_mode"] != "remote",
                        n,
                    )
                    # Only measure direct, timed home-to-site legs.
                    for dep in g.subjects(P.arrivalVisit, n):
                        src = g.value(dep, P.visitedPlace)
                        if val(src, P.placeType) == "home":
                            mins = (
                                datetime.fromisoformat(val(n, S.startDate))
                                - datetime.fromisoformat(val(dep, S.startDate))
                            ).total_seconds() / 60
                            check(
                                "direct_journey",
                                locality(src) == cp["home"] and mins == cp["minutes"],
                                n,
                            )
                            add(d, "direct_minutes", mins)
            elif typ == THREAD:
                sender = g.value(n, S.sender)
                target = g.value(n, S.about)
                category = val(n, P.emailCategory)
                add(d, category + "_email", d)
                if (
                    target
                    and (target, P.meetingMode, None) in g
                    and val(target, P.eventCategory) in ("work", "education")
                ):
                    # Prospective invitations must precede the event. All other
                    # meeting correspondence remains subject to the follow-up test.
                    invitation = val(n, S.genre) == "invitation"
                    meeting_day = day(g.value(target, S.startDate))
                    check(
                        "meeting_invitation" if invitation else "meeting_mail",
                        sender is not None
                        and sender in set(g.objects(target, S.attendee))
                        and (d < meeting_day if invitation else meeting_day <= d),
                        n,
                    )
                    add(
                        d,
                        "meeting_threads",
                        [d, name(n), name(sender), val(target, S.startDate)],
                    )
                if category == "work" and sender and contacts.get(sender) == "work":
                    add(d, "work_correspondents", str(sender))
                if category == "work" and cp["template"] == "retiree":
                    check("retired_no_work_mail", False, n)
                if contacts.get(sender) in ("personal", "family"):
                    add(d, "personal_contacts", str(sender))
            elif typ == P.CallEvent:
                c = g.value(n, P.callWith)
                if contacts.get(c) in ("personal", "family"):
                    add(d, "personal_contacts", str(c))
    last_end = ""
    for j, left in enumerate(sorted(timed)):
        if j:
            check("scheduled_overlap", last_end <= left[0], left[2])
        last_end = max(last_end, left[1]) if j else left[1]
    result = []
    for j, win in enumerate(windows):
        first = [begin, *boundaries][j]
        stop = [*boundaries, after][j]
        months_in = (
            (int(stop[:4]) - int(first[:4])) * 12 + int(stop[5:7]) - int(first[5:7])
        )
        # Only complete months have a guaranteed payday and housing bill.
        full_months = months_in - int(first[8:] != "01")
        for key in ("income_months", "housing_months"):
            complete = {m for m in win[key] if first <= m + "-01" and m < stop[:7]}
            check(key, len(complete) == max(0, full_months), first)
        r = dict(start=first, stop_exclusive=stop, months=months_in)
        for k in (
            "work",
            "education",
            "personal",
            "work_in_person",
            "work_virtual",
            "work_email",
            "personal_email",
            "salary",
            "scholarship",
            "pension",
            "rent",
            "housing_costs",
            "local_shopping",
            "meeting_threads",
            "direct_minutes",
            "basket",
        ):
            r[k] = len(win[k])
        for k in (
            "direct_minutes",
            "salary",
            "pension",
            "rent",
            "housing_costs",
            "scholarship",
        ):
            r[k + "_median"] = statistics.median(win[k]) if win[k] else None
        for k in (
            "commute_days",
            "work_contacts",
            "work_correspondents",
            "personal_contacts",
        ):
            r[k] = len(set(win[k]))
        r["shopping_locations"] = dict(Counter(win["local_shopping"]))
        r["school"] = dict(Counter(win["school"]))
        r["basket_eur"] = round(sum(win["basket"]), 2)
        r["income_samples"] = sorted(win["income_examples"])[:2]
        r["followup_samples"] = sorted(win["meeting_threads"])[:2]
        r["work_samples"] = Counter(win["work"]).most_common(3)
        r["personal_samples"] = Counter(win["personal"]).most_common(4)
        if j:
            for k in ("work_contacts", "work_correspondents", "personal_contacts"):
                r["continuing_" + k] = len(set(win[k]) & set(windows[j - 1][k]))
        result.append(r)
    for tag in ("calendar", "threads", "visits", "transactions"):
        check("all_months_" + tag, len(months[tag]) == month_count, me)
    return dict(
        counts=counts,
        months={k: len(v) for k, v in months.items()},
        windows=result,
        checks=checks,
        failures={k: len(v) for k, v in errors.items()},
        examples={k: v[:4] for k, v in errors.items()},
    ), rows


def compare(first, second, start):
    a = {n: x for n, x in first.items() if x[0] < start}
    b = {n: x for n, x in second.items() if x[0] < start}
    return dict(
        earlier=len(a),
        lost=len(a.keys() - b.keys()),
        added=len(b.keys() - a.keys()),
        modified=sum(a[n] != b[n] for n in a.keys() & b.keys()),
        differing_ids=sorted(k.split("/")[-1] for k in a.keys() ^ b.keys())[:5],
    )


def financial_records(g):
    """Compare facts, independent of context-specific transaction identifiers."""
    data = {"income": [], "housing": [], "utilities": []}
    for node, category in g.subject_objects(P.transactionCategory):
        if str(category) in {"salary", "scholarship", "pension"}:
            data["income"].append(
                tuple(
                    str(g.value(node, key))
                    for key in (
                        S.orderDate,
                        P.transactionCategory,
                        S.price,
                        S.priceCurrency,
                        S.sender,
                    )
                )
            )
    for node, category in g.subject_objects(P.utilityCategory):
        key = "housing" if str(category) in {"rent", "housing_costs"} else "utilities"
        data[key].append(
            tuple(
                str(g.value(node, pred))
                for pred in (
                    S.dateCreated,
                    P.utilityCategory,
                    S.price,
                    S.priceCurrency,
                    S.name,
                    S.about,
                )
            )
        )
    return data


def independent_costs(previous, current, boundary, kind):
    """Moving alone leaves pay intact. Employment changes leave the dwelling intact."""
    keys = ("income",) if kind == "move" else ("housing", "utilities")
    result = {}
    for key in keys:
        old, new = (
            Counter(r for r in data[key] if r[0] >= boundary)
            for data in (previous, current)
        )
        result[key] = dict(
            control=sum(old.values()),
            changed=sum(new.values()),
            removed=sum((old - new).values()),
            added=sum((new - old).values()),
        )
    return result


def one(dest):
    spec = json.loads((dest / "design.json").read_text())
    out = {}
    before = None
    financial_before = None
    for i, version in variants(len(spec["changes"])):
        ds = Dataset()
        path = dest / (version + ".nq")
        assert (
            hashlib.sha256(path.read_bytes()).hexdigest()
            == spec["variants"][version]["sha256"]
        )
        ds.parse(path, format="nquads", bnode_context=_KeepBNodeLabels())
        v, rows = audit(ds, spec, i)
        financial = financial_records(ds.graph(NG["observed_pkg"]))
        if before is not None:
            v["earlier_comparison"] = compare(before, rows, spec["changes"][i - 1][0])
            v["unaffected_finances"] = independent_costs(
                financial_before, financial, *spec["changes"][i - 1][:2]
            )
            for key, result in v["unaffected_finances"].items():
                if not result["control"] or result["removed"] or result["added"]:
                    v["failures"]["changed_" + key] = result
        before = rows
        financial_before = financial
        out[version] = v
        print(
            dest.name,
            version,
            v["failures"],
            v.get("earlier_comparison", ""),
            flush=True,
        )
        del ds
    (dest / "audit.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--cases", nargs="+", type=int)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, folders(args.out, args.cases)))
