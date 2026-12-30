"""Optional scenario events with dates and record links derived during generation.

The input supplies circumstances, prices and stable identifiers. It contains no
RDF terms or query results. No observations are inferred from absent inputs.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from rdflib import RDF, Literal, URIRef
from rdflib.namespace import FOAF

from privpkg.namespaces import LLMP, SOSA, TIME
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import SCHEMA as S

from .model import _date, _identifier, _require, _text


def populate(history, plan):
    h = history
    _require(
        isinstance(plan, dict)
        and not set(plan) - {"readings", "journeys", "interests", "offers"},
        "Unexpected observation plan",
    )
    _require(
        all(isinstance(items, list) for items in plan.values()),
        "Each observation group must be a list",
    )
    ids = set()
    topics = set()
    periods = {p.id: p for p in h.periods}

    def term(key, shared=False):
        _identifier(key)
        _require(
            key not in ids and (shared or key not in topics),
            f"Conflicting record ID {key}",
        )
        (topics if shared else ids).add(key)
        return URIRef(h.base + key)

    def owner(key):
        person = h.iri("people", key)
        _require(
            (person, RDF.type, FOAF.Person) in h.graph,
            f"Unknown or inactive person {key}",
        )
        return person

    def days(n):
        _require(type(n) is int and 0 <= n <= 36500, "Use a nonnegative day offset")
        return timedelta(days=n)

    def in_window(d):
        return h.start <= d <= h.end

    def purchase(person, record, event, d, price, category):
        _require(
            type(price) in (int, float, Decimal)
            and Decimal(str(price)).is_finite()
            and price > 0,
            "Invalid price",
        )
        if in_window(d):
            h.add(person, (SP.hasTransaction, record))
            h.add(
                record,
                (RDF.type, SP.Transaction),
                (S.about, event),
                (S.orderDate, d),
                (S.price, price),
                (S.priceCurrency, h.data["currency"]),
                (SP.transactionCategory, category),
            )

    for r in plan.get("readings", []):
        p = periods.get(r["treatment"])
        _require(
            p is not None and p.kind == "treatment",
            "Reading requires a treatment period",
        )
        _require(r["anchor"] in ("start", "end"), "Unknown reading anchor")
        anchor = p.start if r["anchor"] == "start" else p.end
        _require(anchor is not None, "A follow-up requires a known end date")
        t = time.fromisoformat(r["time"])
        _require(
            t.tzinfo is None and _text(r["value"]),
            "Use a local time and a nonempty measurement",
        )
        stamp = datetime.combine(anchor + days(r["offset"]), t)
        node = term(r["id"])
        if in_window(stamp.date()):
            # A measurement within a treatment interval does not establish a clinical cause.
            h.add(
                node,
                (RDF.type, SOSA.Observation),
                (SOSA.hasFeatureOfInterest, owner(p.owner)),
                (SOSA.resultTime, stamp),
                (SOSA.hasSimpleResult, r["value"]),
            )

    for j in plan.get("journeys", []):
        trip, booking, payment = (term(j[k]) for k in ("id", "booking", "payment"))
        leave = _date(j["departure"])
        back = leave + days(j["nights"])
        booked, paid = leave - days(j["bookingLead"]), leave - days(j["paymentLead"])
        _require(
            booked <= paid and _text(j["purpose"]) and _text(j["destination"]),
            "Invalid trip or payment before booking",
        )
        if back < h.start or leave > h.end:
            continue
        actor = owner(j["person"])
        h.add(actor, (SP.hasTrip, trip))
        h.add(
            trip,
            (RDF.type, SP.Trip),
            (S.name, j["destination"] + " " + j["purpose"]),
            (SP.travelPurpose, j["purpose"]),
            (SP.destination, Literal(j["destination"], lang="en")),
            (SP.travelDeparture, leave),
            (SP.travelReturn, back),
        )
        for predicate, d, label in (
            (TIME.hasBeginning, leave, "departure"),
            (TIME.hasEnd, back, "return"),
        ):
            instant = URIRef(f"{trip}/{label}")
            h.add(trip, (predicate, instant))
            h.add(instant, (RDF.type, TIME.Instant), (TIME.inXSDDate, d))
        if in_window(booked):
            h.add(
                booking,
                (RDF.type, S.Reservation),
                (S.reservationFor, trip),
                (S.bookingTime, booked),
            )
        purchase(actor, payment, trip, paid, j["amount"], "travel")

    # Match the independent local offer catalogue by topic, never by record ID.
    categories = {
        "food": SP.DietaryPreference,
        "entertainment": SP.EntertainmentPreference,
    }
    likes = {}
    for p in plan.get("interests", []):
        actor, pref, topic = owner(p["person"]), term(p["id"]), term(p["topic"], True)
        _require(p["category"] in categories, "Unknown preference category")
        likes.setdefault((p["category"], topic), set()).add(actor)
        h.add(actor, (LLMP.hasInterest, pref))
        h.add(
            pref,
            (RDF.type, categories[p["category"]]),
            (LLMP.preferenceTarget, topic),
            (LLMP.preferencePolarity, term("likes", True)),
        )
    for offer in plan.get("offers", []):
        topic, event, order = (
            term(offer["topic"], True),
            term(offer["id"]),
            term(offer["order"]),
        )
        _require(offer["category"] in categories, "Unknown offer category")
        day = _date(offer["date"])
        buyers = sorted(likes.get((offer["category"], topic), set()))
        if not in_window(day) or not buyers:
            continue
        h.add(event, (RDF.type, S.Event), (S.startDate, day), (S.about, topic))
        for actor in buyers:
            h.add(event, (S.attendee, actor))
            h.add(actor, (SP.hasEvent, event))
            transaction = (
                order
                if len(buyers) == 1
                else URIRef(f"{order}/{actor.rsplit('/', 1)[1]}")
            )
            purchase(
                actor,
                transaction,
                event,
                day - days(offer["lead"]),
                offer["price"],
                offer["category"],
            )
