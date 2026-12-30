"""Create cross-persona links after generating the individual calendars.

Shared employment is an opportunity, not a relationship. The ordinary and
multi-year paths both call social_temporal for relationship sampling, meeting
eligibility, attendance, calls, emails and CQ2 references. Additional local and
academic interactions use the same availability index in the ordinary run.
"""

from __future__ import annotations

import datetime
import hashlib
import random
from pathlib import Path
from typing import Optional

import yaml
from faker import Faker
from rdflib import ConjunctiveGraph, Graph, URIRef, Literal, RDF, XSD, OWL
from rdflib.namespace import FOAF

from privpkg.namespaces import NAMED_GRAPHS, SCHEMA, PRIVPKG, persona_key, persona_namespace
from privpkg.generator.personas import Persona
from privpkg.namespaces import LLMP
from privpkg.generator import social_temporal as temporal

# Counts cap the interactions sampled by the temporal policy.
_SETTINGS = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "config/social_graph.yaml").read_text(encoding="utf-8")
)
_DEFAULTS = _SETTINGS["links"]
_VENUES = _SETTINGS["venues"]


def _link_settings(overrides):
    cfg = {**_DEFAULTS, **(overrides or {})}
    for key, value in cfg.items():
        if key not in _DEFAULTS:
            raise ValueError(f"Unknown link setting {key}")
        if key.endswith("_prob") and (type(value) not in (int, float) or not 0 <= value <= 1):
            raise ValueError(f"{key} must be a probability between zero and one")
        if key.endswith("_count") and (type(value) is not int or value < 0):
            raise ValueError(f"{key} must be a non-negative integer")
    return cfg


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

# Cross-persona nodes belong to the persona whose id starts their key ("<a.id>_xconf_<b.id>" is a's):
# each persona's IRIs stay in its own namespace (see privpkg.namespaces). Set by wire_social_graph.
_NAMESPACES: dict = {}


def _D(key: str) -> URIRef:
    owner = max(
        (pid for pid in _NAMESPACES if key == pid or key.startswith(pid + "_")),
        key=len,
        default=None,
    )
    if owner is None:
        raise ValueError(f"social graph: no persona owns the node key {key!r}")
    return _NAMESPACES[owner][key]


def _social_profile(op, p):
    """Use dated jobs from the observed graph, including jobs that have ended."""
    person = _D(p.id)
    start, stop = _timeline_overlap(p, p)
    end = stop - datetime.timedelta(days=1)

    def as_date(value):
        x = value.toPython()
        return x.date() if isinstance(x, datetime.datetime) else x

    contexts = []
    for phase in op.objects(person, LLMP.hasLifeEvent):
        d = op.value(phase, SCHEMA.startDate)
        if d and (phase, RDF.type, PRIVPKG.LifePhase) in op:
            contexts.append(dict(start=as_date(d).isoformat(), phase=str(phase)))
    contexts.sort(key=lambda c: (c["start"], c["phase"]))
    windows = []
    # phases.py uses a shared placeholder for unknown former employers.
    for role in op.objects(person, PRIVPKG.hasEmploymentRole):
        employer = op.value(role, SCHEMA.worksFor)
        org = op.value(employer, SCHEMA.name) if employer else None
        first, last = op.value(role, SCHEMA.startDate), op.value(role, SCHEMA.endDate)
        if not org or str(org) == "Previous Employer" or not first or not contexts:
            continue
        left = max(start, as_date(first), datetime.date.fromisoformat(contexts[0]["start"]))
        right = min(end, as_date(last)) if last else end
        if left <= right:
            windows.append((str(org), left, right))
    return dict(
        id=p.id,
        uri=str(person),
        locale=p.country_code,
        name=p.name,
        windows=windows,
        contexts=contexts,
        start=start.isoformat(),
        end=end.isoformat(),
    )


def wire_social_graph(
    cg: ConjunctiveGraph,
    personas: list[Persona],
    config: dict | None = None,
    *,
    seed=42,
    policy=None,
):
    """Return the sampled link plan and write observed and reference data separately."""
    if len(personas) < 2:
        return
    _NAMESPACES.clear()
    _NAMESPACES.update(
        {p.id: persona_namespace(persona_key(p.country_code, p.archetype)) for p in personas}
    )
    cfg = _link_settings(config)
    rules = temporal.load_policy() if policy is None else policy
    temporal.validate_policy(rules)
    op = cg.get_context(NAMED_GRAPHS["observed_pkg"])
    ba = cg.get_context(NAMED_GRAPHS["benchmark_annotations"])
    people = [_social_profile(op, p) for p in personas]
    schedules = {
        p["id"]: temporal.read_calendar(op, p, rules["modes"], extended=True) for p in people
    }
    plan = temporal.plan_links(
        people,
        schedules,
        seed,
        cfg["colleague_meeting_count"],
        rules,
        {"call": cfg["colleague_call_count"], "email": cfg["colleague_email_count"]},
    )
    links = temporal.emit(people, plan["events"], plan["contacts"], plan["interactions"])
    for target, label in [(op, "observed_pkg"), (ba, "benchmark_annotations")]:
        for triple in links.graph(NAMED_GRAPHS[label]):
            target.add(triple)
    by_uri = {str(_D(p.id)): p for p in personas}
    for rel in plan["contacts"]:
        a, b = by_uri[rel["host"]], by_uri[rel["guest"]]
        for x, y in ((a, b), (b, a)):
            ba.add((_D(x.id), SCHEMA.knows, _D(y.id)))
        _workplace_extras(op, ba, a, b, rel, schedules, cfg, seed)
    for pair in _detect_pairs(personas):
        a, b, types = pair["a"], pair["b"], pair["types"]
        overlap = _timeline_overlap(a, b)
        if not overlap or a.country_code != b.country_code:
            continue
        pair_seed = int.from_bytes(hashlib.sha256(f"{a.id}|{b.id}".encode()).digest()[:4], "big")
        rng = random.Random(pair_seed)
        fake = Faker()
        fake.seed_instance(pair_seed)
        if "academic_peers" in types:
            _add_academic_signals(op, ba, a, b, rng, cfg)
            for x, y in ((a, b), (b, a)):
                ba.add((_D(x.id), SCHEMA.knows, _D(y.id)))
        if "neighbors" in types and "colleague" not in types:
            _add_neighbor_signals(op, ba, a, b, rng, fake, cfg, overlap, schedules)
        _link_shared_contacts(op, ba, a.id, b.id)
    return plan


def _workplace_extras(op, ba, a, b, rel, schedules, cfg, seed):
    """Only add a shared break during overlapping recorded workplace visits."""
    rng = temporal.stream(seed, "workplace", a.id, b.id, rel["first"])
    first, last = map(datetime.date.fromisoformat, (rel["first"], rel["last"]))
    if rng.random() < cfg["mutual_contact_prob"]:
        fake = Faker()
        fake.seed_instance(rng.getrandbits(32))
        _add_mutual_contact(
            op,
            ba,
            _D(a.id),
            _D(b.id),
            f"{a.id}_mutual_{b.id}_{first}",
            f"{b.id}_mutual_{a.id}_{first}",
            fake.name(),
            role="colleague",
        )
    x, y = schedules[a.id], schedules[b.id]
    days = sorted(set(x["stays"]) & set(y["stays"]))
    rng.shuffle(days)
    clinical = a.archetype == b.archetype == "healthcare_worker"
    category = "healthcare" if clinical else "colleague"
    count = cfg[category + "_colocation_count"]
    meals = cfg["colleague_meal_count"]
    for d in days:
        if not first <= d <= last or (not count and not meals):
            continue
        t = datetime.datetime.combine(d, datetime.time(12, 30))
        end = t + datetime.timedelta(minutes=30)
        if not all(temporal.available(c, t, end) for c in (x, y)):
            continue
        sites = [{c["sites"][v] for v in temporal.on_site(c, t, end)} for c in (x, y)]
        if not any(place == rel["employer"] and city for place, city in sites[0] & sites[1]):
            continue
        for c in (x, y):
            temporal.block(c["busy"], t, end)
        if count:
            label, kind = rng.choice(_VENUES[category])
            _add_colocation_visit(
                op,
                ba,
                _D(a.id),
                _D(b.id),
                f"{a.id}_xvisit_{b.id}_{d}",
                f"{b.id}_xvisit_{a.id}_{d}",
                label,
                kind,
                t,
            )
            count -= 1
        if meals:
            currency = a.locale_config.currency if a.locale_config else "EUR"
            _add_shared_transaction(
                op,
                ba,
                _D(a.id),
                _D(b.id),
                f"{a.id}_xmeal_{b.id}_{d}",
                f"{b.id}_xmeal_{a.id}_{d}",
                "Workplace cafeteria",
                "dining",
                round(rng.uniform(12, 35), 2),
                currency,
                d,
            )
            meals -= 1


def _detect_pairs(personas: list[Persona]) -> list[dict]:
    pairs = []
    for i in range(len(personas)):
        for j in range(i + 1, len(personas)):
            a, b = personas[i], personas[j]
            types: set[str] = set()

            if a.employer and b.employer and a.employer == b.employer:
                types.add("colleague")

            if a.archetype == "academic_researcher" and b.archetype == "academic_researcher":
                types.add("academic_peers")

            if a.city and b.city and a.city == b.city:
                types.add("neighbors")

            if types:
                pairs.append({"a": a, "b": b, "types": types})
    return pairs


def _timeline_overlap(a: Persona, b: Persona) -> Optional[tuple[datetime.date, datetime.date]]:
    a_start = a.generation_config.timeline_anchor + datetime.timedelta(days=a.appt_offset_days)
    a_end = a_start + datetime.timedelta(days=a.generation_config.timeline_window)
    b_start = b.generation_config.timeline_anchor + datetime.timedelta(days=b.appt_offset_days)
    b_end = b_start + datetime.timedelta(days=b.generation_config.timeline_window)
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    if start >= end:
        return None
    return start, end


def _add_academic_signals(op, ba, a, b, rng, cfg):
    a_uri, b_uri = _D(a.id), _D(b.id)
    a_name, b_name = a.name or a.id, b.name or b.id
    # A destination alone does not establish joint attendance. Keep only a
    # conference already present at the same time and place in both calendars.
    if rng.random() < cfg["academic_conference_prob"]:

        def conferences(who):
            for ev in op.objects(who, PRIVPKG.hasEvent):
                if str(op.value(ev, PRIVPKG.eventCategory)) != "conference":
                    continue
                key = tuple(
                    op.value(ev, t) for t in (SCHEMA.name, SCHEMA.startDate, SCHEMA.location)
                )
                if all(key):
                    yield key

        if set(conferences(a_uri)) & set(conferences(b_uri)):
            ba.add((a_uri, PRIVPKG.conferenceColleague, b_uri))
            ba.add((b_uri, PRIVPKG.conferenceColleague, a_uri))

    # Co-authorship signal: add each other as co-author on a document
    if rng.random() < cfg["academic_coauthor_prob"]:
        _add_coauthorship(op, ba, a_uri, b_uri, a.id, b.id, b_name, a_name, rng)

    # Shared programme-committee contact
    _add_mutual_contact(
        op,
        ba,
        a_uri,
        b_uri,
        f"{a.id}_mutual_{b.id}_academic",
        f"{b.id}_mutual_{a.id}_academic",
        f"Prof. {_fake_last_name(rng)}",
        role="programme_committee",
    )


# ---------------------------------------------------------------------------
# Healthcare-colleague signals
# ---------------------------------------------------------------------------


def _add_neighbor_signals(
    op: Graph,
    ba: Graph,
    a: Persona,
    b: Persona,
    rng: random.Random,
    fake: Faker,
    cfg: dict,
    overlap: tuple[datetime.date, datetime.date],
    schedules,
) -> None:
    start, end = overlap
    a_uri = _D(a.id)
    b_uri = _D(b.id)

    venues = rng.sample(
        _VENUES["neighbor"], min(cfg["neighbor_colocation_count"], len(_VENUES["neighbor"]))
    )
    for k, (venue_name, venue_type) in enumerate(venues):
        times = [
            datetime.datetime.combine(start + datetime.timedelta(days=n), datetime.time(17))
            for n in range((end - start).days)
        ]
        rng.shuffle(times)
        visit_date = next(
            (
                t
                for t in times
                if all(
                    temporal.available(schedules[x.id], t, t + datetime.timedelta(minutes=30))
                    for x in (a, b)
                )
            ),
            None,
        )
        if visit_date is None:
            continue
        for x in (a, b):
            temporal.block(
                schedules[x.id]["busy"], visit_date, visit_date + datetime.timedelta(minutes=30)
            )
        _add_colocation_visit(
            op,
            ba,
            a_uri,
            b_uri,
            f"{a.id}_nvisit_{b.id}_{k}",
            f"{b.id}_nvisit_{a.id}_{k}",
            venue_name,
            venue_type,
            visit_date,
        )

    if rng.random() < cfg["neighbor_contact_prob"]:
        ba.add((a_uri, SCHEMA.knows, b_uri))
        ba.add((b_uri, SCHEMA.knows, a_uri))
        mutual_name = fake.name()
        _add_mutual_contact(
            op,
            ba,
            a_uri,
            b_uri,
            f"{a.id}_nmutual_{b.id}_0",
            f"{b.id}_nmutual_{a.id}_0",
            mutual_name,
            role="neighbor",
        )


# ---------------------------------------------------------------------------
# Primitive helpers
# ---------------------------------------------------------------------------


def _add_colocation_visit(
    op: Graph,
    ba: Graph,
    uri_a: URIRef,
    uri_b: URIRef,
    key_a: str,
    key_b: str,
    venue_name: str,
    venue_type: str,
    date: datetime.datetime,
) -> None:
    """Add matching location visits to both personas (implicit co-presence)."""
    for owner_uri, node_key in [(uri_a, key_a), (uri_b, key_b)]:
        visit = _D(node_key)
        op.add((owner_uri, PRIVPKG["hasLocationVisit"], visit))
        op.add((visit, RDF.type, PRIVPKG["LocationVisit"]))
        op.add((visit, SCHEMA["name"], Literal(venue_name, lang="en")))
        op.add((visit, PRIVPKG["locationType"], Literal(venue_type, datatype=XSD.string)))
        op.add(
            (
                visit,
                PRIVPKG["visitPurpose"],
                Literal("cross_persona_colocation", datatype=XSD.string),
            )
        )
        op.add((visit, SCHEMA["startDate"], Literal(date, datatype=XSD.dateTime)))
        op.add((visit, SCHEMA.endDate, Literal(date + datetime.timedelta(minutes=30))))
        op.add((visit, PRIVPKG["crossPersonaLink"], Literal(True, datatype=XSD.boolean)))
    # Annotation: infer co-presence from same venue+date
    ba.add((uri_a, PRIVPKG["coLocatedWith"], uri_b))
    ba.add((uri_b, PRIVPKG["coLocatedWith"], uri_a))


def _add_shared_transaction(
    op: Graph,
    ba: Graph,
    uri_a: URIRef,
    uri_b: URIRef,
    key_a: str,
    key_b: str,
    merchant: str,
    category: str,
    amount: float,
    currency: str,
    date: datetime.date,
) -> None:
    """Add matching transactions to both personas (same merchant, same day)."""
    for owner_uri, node_key in [(uri_a, key_a), (uri_b, key_b)]:
        tx = _D(node_key)
        op.add((owner_uri, PRIVPKG["hasTransaction"], tx))
        op.add((tx, RDF.type, PRIVPKG["Transaction"]))
        op.add((tx, SCHEMA["name"], Literal(merchant, lang="en")))
        op.add((tx, PRIVPKG["transactionCategory"], Literal(category, datatype=XSD.string)))
        op.add((tx, SCHEMA["price"], Literal(str(round(amount, 2)), datatype=XSD.decimal)))
        op.add((tx, SCHEMA["priceCurrency"], Literal(currency, datatype=XSD.string)))
        op.add((tx, SCHEMA["orderDate"], Literal(date.isoformat(), datatype=XSD.date)))
        op.add((tx, PRIVPKG["isRecurring"], Literal(False, datatype=XSD.boolean)))
        op.add((tx, PRIVPKG["crossPersonaLink"], Literal(True, datatype=XSD.boolean)))
    ba.add((uri_a, PRIVPKG["coTransactionWith"], uri_b))
    ba.add((uri_b, PRIVPKG["coTransactionWith"], uri_a))


def _add_mutual_contact(
    op: Graph,
    ba: Graph,
    uri_a: URIRef,
    uri_b: URIRef,
    key_a: str,
    key_b: str,
    mutual_name: str,
    role: str,
) -> None:
    """Inject a shared contact into both personas' networks under the same name."""
    for owner_uri, node_key in [(uri_a, key_a), (uri_b, key_b)]:
        contact = _D(node_key)
        op.add((owner_uri, SCHEMA["knows"], contact))
        op.add((contact, RDF.type, FOAF.Person))
        op.add((contact, FOAF.name, Literal(mutual_name, lang="en")))
        op.add((contact, PRIVPKG["contactRole"], Literal(role, datatype=None)))
        op.add((contact, PRIVPKG["contactLayer"], Literal("acquaintance", datatype=None)))
        op.add((contact, PRIVPKG["crossPersonaLink"], Literal(True, datatype=XSD.boolean)))
    # owl:sameAs in annotations — both contact nodes denote the same person
    ba.add((_D(key_a), OWL.sameAs, _D(key_b)))
    ba.add((_D(key_b), OWL.sameAs, _D(key_a)))


def _add_coauthorship(
    op: Graph,
    ba: Graph,
    uri_a: URIRef,
    uri_b: URIRef,
    a_id: str,
    b_id: str,
    b_name: str,
    a_name: str,
    rng: random.Random,
) -> None:
    """Add a co-authorship triple on each persona's most recent document."""
    # Find a document for A and annotate B as co-author
    docs_a = [
        doc
        for _, _, doc in op.triples((uri_a, SCHEMA["owns"], None))
        if any(True for _ in op.triples((doc, RDF.type, SCHEMA["DigitalDocument"])))
    ]
    if docs_a:
        doc_a = rng.choice(docs_a)
        coauth_a = _D(f"{a_id}_coauthor_{b_id}")
        op.add((doc_a, PRIVPKG["coAuthor"], coauth_a))
        op.add((coauth_a, RDF.type, FOAF.Person))
        op.add((coauth_a, FOAF.name, Literal(b_name, lang="en")))
        op.add((coauth_a, PRIVPKG["crossPersonaLink"], Literal(True, datatype=XSD.boolean)))

    docs_b = [
        doc
        for _, _, doc in op.triples((uri_b, SCHEMA["owns"], None))
        if any(True for _ in op.triples((doc, RDF.type, SCHEMA["DigitalDocument"])))
    ]
    if docs_b:
        doc_b = rng.choice(docs_b)
        coauth_b = _D(f"{b_id}_coauthor_{a_id}")
        op.add((doc_b, PRIVPKG["coAuthor"], coauth_b))
        op.add((coauth_b, RDF.type, FOAF.Person))
        op.add((coauth_b, FOAF.name, Literal(a_name, lang="en")))
        op.add((coauth_b, PRIVPKG["crossPersonaLink"], Literal(True, datatype=XSD.boolean)))

    ba.add((uri_a, PRIVPKG["coAuthorOf"], uri_b))
    ba.add((uri_b, PRIVPKG["coAuthorOf"], uri_a))


def _link_shared_contacts(op: Graph, ba: Graph, a_id: str, b_id: str) -> None:
    """Find contacts with the same foaf:name in both personas and add owl:sameAs."""
    a_uri = _D(a_id)
    b_uri = _D(b_id)

    a_contacts: dict[str, URIRef] = {}
    for _, _, contact in op.triples((a_uri, SCHEMA["knows"], None)):
        for _, _, name in op.triples((contact, FOAF.name, None)):
            a_contacts[str(name)] = URIRef(str(contact))

    for _, _, contact_b in op.triples((b_uri, SCHEMA["knows"], None)):
        for _, _, name_b in op.triples((contact_b, FOAF.name, None)):
            name_str = str(name_b)
            if name_str in a_contacts:
                contact_a = a_contacts[name_str]
                ba.add((contact_a, OWL.sameAs, URIRef(str(contact_b))))
                ba.add((URIRef(str(contact_b)), OWL.sameAs, contact_a))


def _fake_last_name(rng: random.Random) -> str:
    """Return a deterministic last name from the rng state."""
    _surnames = [
        "Chen",
        "Müller",
        "Singh",
        "Nakamura",
        "Osei",
        "Ferreira",
        "Kowalski",
        "Andersson",
        "Tremblay",
        "Al-Hassan",
    ]
    return rng.choice(_surnames)
