"""Conservative, atomic updates of approved participant and appointment changes."""

import re
from collections import defaultdict
from datetime import datetime, timedelta

from rdflib import Literal, URIRef

from paired_long.base import P, S
from paired_long.review import groups


def literal_like(value, original):
    return Literal(value, lang=original.language, datatype=original.datatype)


def proposals(reviews):
    options = defaultdict(set)
    for result in reviews.values():
        for key, decision in result.get("verify", {}).items():
            if decision["approved"]:
                options[key].add(result["editor"][key]["choice"])
    return options


def propose_changes(g, ann, env, xs, choice, busy):
    """Prepare a set of substitutions. Changing a single contact can involve many dates."""
    substitutions = []

    def change(graph, n, p, old, new):
        if (n, p, old) not in graph or (n, p, new) in graph:
            raise ValueError("inconsistent reference")
        substitutions.append((graph, n, p, old, new))

    kind, val = choice.split("=", 1)
    if kind == "shift":
        if (
            len(xs) != 1
            or xs[0]["recurring"]
            or int(val) not in (-60, -30, -15, 15, 30, 60)
        ):
            raise ValueError("unsupported time change")
        x = xs[0]
        n = URIRef(x["iri"])
        if (
            x["mode"] != "virtual"
            or any(g.subjects(S.about, n))
            or any(ann.subjects(P.mentionSource, n))
        ):
            raise ValueError("linked records or journeys require a new schedule")
        if re.search(r"\d[:h]\d|\b(?:am|pm)\b", x["subject"], re.I):
            raise ValueError("explicit time in subject")
        new = [
            datetime.fromisoformat(x[k]) + timedelta(minutes=int(val))
            for k in ["start", "end"]
        ]
        day = x["start"][:10]
        if new[0].hour < 8 or new[1] > datetime.fromisoformat(day + "T20:00"):
            raise ValueError("outside meeting hours")
        if any(
            other != x["id"]
            and (not end or start < new[1].isoformat() and end > new[0].isoformat())
            for start, end, other in busy[day]
        ):
            raise ValueError("overlap or incomplete evidence")
        for prop, new_time in zip((S.startDate, S.endDate), new):
            (old,) = g.objects(n, prop)
            change(g, n, prop, old, literal_like(new_time.isoformat(), old))
    elif kind == "contact":
        for x in xs:
            registry = env["contexts"][x["phase"]]["registry"]
            previous = registry[x["participant"]]
            replacement = registry.get(val)
            if (
                not replacement
                or replacement["type"] != "work"
                or x["category"] not in ("work", "education")
            ):
                raise ValueError("replacement is unavailable in this employment")
            old, new = URIRef(previous["uri"]), URIRef(replacement["uri"])
            if not any(g.triples((new, None, None))):
                raise ValueError("unknown participant")
            n = URIRef(x["iri"])

            def check_text(z):
                for prop in (S.name, P.emailBody, S.description):
                    for text in g.objects(z, prop):
                        if any(
                            len(part) > 1
                            and re.search(
                                r"\b" + re.escape(part) + r"\b", str(text), re.I
                            )
                            for part in previous["name"].split()
                        ):
                            raise ValueError("participant named in text")
                for mention in ann.subjects(P.mentionSource, z):
                    if (mention, P.mentionsEntity, old) in ann and (
                        mention,
                        P.mentionField,
                        P.senderName,
                    ) not in ann:
                        raise ValueError("entity mentioned outside sender field")

            check_text(n)
            for prop in (S.organizer, S.attendee, P.involvesEntity):
                change(g, n, prop, old, new)
            for mail in g.subjects(S.about, n):
                if (mail, P.visitPurpose, None) in g and (
                    mail,
                    P.emailBody,
                    None,
                ) not in g:
                    continue
                check_text(mail)
                name = g.value(mail, P.senderName)
                if str(name) != previous["name"] or (mail, P.emailBody, None) not in g:
                    raise ValueError("ambiguous related record")
                for prop in (S.sender, P.involvesEntity):
                    change(g, mail, prop, old, new)
                change(
                    g, mail, P.senderName, name, literal_like(replacement["name"], name)
                )
                for mention in ann.subjects(P.mentionSource, mail):
                    if (mention, P.mentionField, P.senderName) in ann:
                        surface = ann.value(mention, P.surfaceForm)
                        if str(surface) != previous["name"]:
                            raise ValueError("sender name mismatch")
                        change(
                            ann,
                            mention,
                            P.surfaceForm,
                            surface,
                            literal_like(replacement["name"], surface),
                        )
                        change(ann, mention, P.mentionsEntity, old, new)
    else:
        raise ValueError("unknown proposal")
    return substitutions


def apply(g, ann, env, view, reviews):
    grouped, _ = groups(view, env)
    busy = {d: [list(x) for x in rows] for d, rows in view["busy"].items()}
    report = []
    for group, options in proposals(reviews).items():
        record = dict(group=group, options=sorted(options), applied=False)
        report.append(record)
        if len(options) != 1:
            record["reason"] = "quarterly reviews disagree"
            continue
        (choice,) = options
        try:
            substitutions = propose_changes(g, ann, env, grouped[group], choice, busy)
        except (ValueError, KeyError) as err:
            record["reason"] = str(err)
            continue
        for graph, n, p, old, new in substitutions:
            graph.remove((n, p, old))
            graph.add((n, p, new))
        if choice.startswith("shift="):
            x = grouped[group][0]
            for row in busy[x["start"][:10]]:
                if row[2] == x["id"]:
                    row[:2] = [
                        str(g.value(URIRef(x["iri"]), p))
                        for p in (S.startDate, S.endDate)
                    ]
        record.update(
            applied=True,
            events=[x["id"] for x in grouped[group]],
            fields=len(substitutions),
        )
    return report
