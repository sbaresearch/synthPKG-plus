"""One independently specified, evidence-bearing regression case per paper CQ."""

from privpkg.namespaces import NAMED_GRAPHS
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import SCHEMA as S
from privpkg.timeline.generate import generate_dataset
from rdflib import RDF, Graph, Literal, Namespace, URIRef

from .common import SRC, findings, read, save, table

BASE = "https://w3id.org/synthpkg/data/history/austria/"
PREFIX = f"""BASE <{BASE}>
PREFIX p: <{SP}>
PREFIX s: <{S}>
PREFIX l: <https://w3id.org/llm-persona#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX so: <http://www.w3.org/ns/sosa/>
PREFIX time: <http://www.w3.org/2006/time#>
"""
# Explicit additional observations. Kept apart from the generated evidence.
EXTRA = """
<clinic-observation> a so:Observation ; so:hasFeatureOfInterest <people/hanna> ;
    so:resultTime "2024-03-16T08:10:00"^^xsd:dateTime ; so:hasSimpleResult "73 bpm" .
<outside> a so:Observation ; so:hasFeatureOfInterest <people/hanna> ;
    so:resultTime "2024-07-02T08:10:00"^^xsd:dateTime ; so:hasSimpleResult "72 bpm" .
<people/mara> p:hasTrip <berlin> ; p:hasTransaction <deposit>, <ticket>, <lunch> .
<berlin> a p:Trip ; s:name "Berlin workshop" ; p:travelPurpose "workshop" ;
    p:destination "Berlin"@en ; p:travelDeparture "2025-05-07"^^xsd:date ;
    p:travelReturn "2025-05-09"^^xsd:date ; time:hasBeginning <depart> ; time:hasEnd <return> .
<booking> a s:Reservation ; s:reservationFor <berlin> ; s:bookingTime "2025-04-04"^^xsd:date .
<deposit> a p:Transaction ; s:about <berlin> ; s:orderDate "2025-04-05"^^xsd:date ;
    s:price 125 ; s:priceCurrency "EUR" ; p:transactionCategory "travel" .
<people/mara> l:hasInterest <music>, <diet> .
<diet> a p:DietaryPreference ; l:preferenceTarget <vegetarian> ; l:preferencePolarity <likes> .
<music> a p:EntertainmentPreference ; l:preferenceTarget <jazz> ; l:preferencePolarity <likes> .
<ticket> a p:Transaction ; s:about <concert> ; p:transactionCategory "entertainment" ;
    s:priceCurrency "EUR" ; s:price 23 ; s:orderDate "2025-03-02"^^xsd:date .
<lunch> a p:Transaction ; s:about <meal> ; p:transactionCategory "food" ;
    s:priceCurrency "EUR" ; s:price 12 ; s:orderDate "2025-03-01"^^xsd:date .
<meal> a s:Event ; s:attendee <people/mara> ; s:about <vegetarian> ; s:startDate "2025-03-01"^^xsd:date .
<concert> a s:Event ; s:attendee <people/mara> ; s:about <jazz> ; s:startDate "2025-03-04"^^xsd:date .
"""
# No query is used to produce any reference answer. IDs are part of the tuple.
CASES = [
    (
        "Which positions did Mara hold on 30 June and 1 July 2024, for whom and under which arrangement?",
        """SELECT ?date ?role ?employer ?job ?mode WHERE { VALUES ?date { "2024-06-30"^^xsd:date "2024-07-01"^^xsd:date }
 <people/mara> p:hasEmploymentRole ?role .
 ?role s:worksFor ?employer ; s:roleName ?job ; p:roleWorkMode ?mode ; s:startDate ?start .
 OPTIONAL { ?role s:endDate ?end }
 FILTER(?start <= ?date && (!BOUND(?end) || ?end >= ?date)) }""",
        [
            [
                "2024-06-30",
                "periods/nordlicht",
                "organisations/north",
                "Designer",
                "onsite",
            ],
            [
                "2024-07-01",
                "periods/feldweg",
                "organisations/field",
                "Lead designer",
                "onsite",
            ],
        ],
    ),
    (
        "What activity did Mara and Hanna share in March 2025 and how are they connected?",
        """SELECT ?rel ?type ?event WHERE {
 <people/mara> p:hasPersonalRelationship ?rel ; p:hasEvent ?event .
 ?rel p:relContact <people/hanna> ; p:relationshipType ?type .
 <people/hanna> p:hasEvent ?event . ?event s:startDate ?d ; s:attendee <people/hanna>, <people/mara> .
 FILTER(STRSTARTS(STR(?d),"2025-03")) }""",
        [
            [
                "relationships/photos/participant",
                "hobby participant",
                "records/photos/hobby/2025-03-21",
            ]
        ],
    ),
    (
        "Which club and independent hobby activities did Mara attend in September and October 2024?",
        """SELECT ?period ?activity WHERE {
 ?period p:owner <people/mara> ; p:kind ?kind . VALUES ?kind {"club" "hobby"}
 ?activity p:period ?period ; p:kind ?kind ; s:startDate ?day .
 FILTER(SUBSTR(STR(?day),1,7) IN ("2024-09","2024-10")) }""",
        [
            ["periods/rowing", "records/rowing/club/2024-09-17"],
            ["periods/photos", "records/photos/hobby/2024-09-21"],
            ["periods/photos", "records/photos/hobby/2024-10-21"],
        ],
    ),
    (
        "Which review, invitation and salary record connect Mara with Feldweg in July 2024?",
        """SELECT ?review ?inv ?salary WHERE {
 <people/mara> p:hasEvent ?review ; p:hasTransaction ?salary .
 ?review s:organizer <organisations/field> ; s:startDate ?d .
 ?inv s:about ?review ; s:sender <organisations/field> .
 ?salary s:sender <organisations/field> ; s:orderDate ?paid ; p:kind "salary" .
 FILTER(STRSTARTS(STR(?d),"2024-07") && STRSTARTS(STR(?paid),"2024-07")) }""",
        [
            [
                "records/feldweg/review/2024-07-12",
                "records/feldweg/review/2024-07-12/invitation",
                "records/feldweg/salary/2024-07-25",
            ]
        ],
    ),
    (
        "When and how often did Mara arrive at work during July and August 2024?",
        """SELECT ?where ?visit ?when WHERE {
 <people/mara> p:hasLocationVisit ?visit . ?visit p:visitPurpose "commute_arrive" ;
 p:visitedPlace ?where ; s:startDate ?when .
 FILTER(SUBSTR(STR(?when),1,7) IN ("2024-07","2024-08")) }""",
        [
            [
                "workplaces/feldweg",
                "records/feldweg/commute/2024-07-16/arrival",
                "2024-07-16T09:00:00",
            ],
            [
                "workplaces/feldweg",
                "records/feldweg/commute/2024-08-16/arrival",
                "2024-08-16T09:00:00",
            ],
        ],
    ),
    (
        "Who paid Hanna and Mara before and after retirement and the change of employer?",
        """SELECT ?person ?record ?payer ?amount ?role WHERE {
 VALUES (?person ?month) { (<people/hanna> "2023-12") (<people/hanna> "2024-01")
 (<people/mara> "2024-06") (<people/mara> "2024-07") }
 ?person p:hasTransaction ?record . ?record p:incomeTransaction true ; p:period ?role ; s:sender ?payer ;
 s:price ?amount ; s:orderDate ?d . FILTER(STRSTARTS(STR(?d),?month)) }""",
        [
            [
                "people/hanna",
                "records/atelier/salary/2023-12-25",
                "organisations/atelier",
                "2670",
                "periods/atelier",
            ],
            [
                "people/hanna",
                "records/pension/pension/2024-01-25",
                "organisations/fund",
                "1890",
                "periods/pension",
            ],
            [
                "people/mara",
                "records/nordlicht/salary/2024-06-25",
                "organisations/north",
                "2480",
                "periods/nordlicht",
            ],
            [
                "people/mara",
                "records/feldweg/salary/2024-07-25",
                "organisations/field",
                "2880",
                "periods/feldweg",
            ],
        ],
    ),
    (
        "Which March 2024 appointment and measurements fall within Hanna’s treatment?",
        """SELECT ?period ?appointment ?measurement ?result WHERE {
 ?period a p:TreatmentPeriod ; p:owner <people/hanna> ; s:startDate ?a ; s:endDate ?b .
 ?appointment p:period ?period ; p:kind "appointment" ; s:startDate ?day .
 ?measurement so:hasFeatureOfInterest <people/hanna> ; so:resultTime ?t ; so:hasSimpleResult ?result .
 FILTER(STRSTARTS(STR(?day),"2024-03") && SUBSTR(STR(?t),1,10)>=STR(?a) && SUBSTR(STR(?t),1,10)<=STR(?b)) }""",
        [
            [
                "periods/therapy",
                "records/therapy/appointment/2024-03-08",
                "clinic-observation",
                "73 bpm",
            ]
        ],
    ),
    (
        "Which tutorial and invitation belong to each of Noa’s enrolments in April 2025?",
        """SELECT ?course ?event ?inv WHERE {
 ?course a p:EducationPhase ; p:owner <people/noa> ; p:agent ?provider .
 ?event p:duringStudy ?course ; s:startDate ?day . ?inv s:about ?event ; s:sender ?provider .
 FILTER(STRSTARTS(STR(?day),"2025-04")) }""",
        [
            [
                "periods/degree",
                "records/degree/tutorial/2025-04-08",
                "records/degree/tutorial/2025-04-08/invitation",
            ],
            [
                "periods/certificate",
                "records/certificate/tutorial/2025-04-08",
                "records/certificate/tutorial/2025-04-08/invitation",
            ],
        ],
    ),
    (
        "What changed in Mara’s commute between February and March 2025?",
        """SELECT ?trip ?home ?work ?mode WHERE {
 <people/mara> p:hasEvent ?trip . ?trip p:atHome/s:addressLocality ?home ; p:period/p:workplace ?work ;
 p:mode ?mode ; s:startDate ?day . FILTER(SUBSTR(STR(?day),1,7) IN ("2025-02","2025-03")) }""",
        [
            ["records/feldweg/commute/2025-02-14", "Linz", "Wels", "car"],
            ["records/feldweg/commute/2025-03-14", "Wels", "Wels", "car"],
        ],
    ),
    (
        "When did residence and ownership of the Linz house end, and which vehicle was used after moving?",
        """SELECT ?home ?lived ?owned ?left ?sold ?trip ?vehicle ?asset WHERE {
 ?lived a p:HousingPhase ; p:asset ?home ; s:endDate ?left ; p:owner <people/mara> .
 ?owned a p:Ownership ; p:asset ?home ; s:endDate ?sold ; p:owner <people/mara> .
 ?trip p:usesVehicle ?vehicle ; s:startDate ?d ; s:attendee <people/mara> . ?vehicle p:asset ?asset .
 FILTER(STRSTARTS(STR(?d),"2025-03")) }""",
        [
            [
                "assets/home",
                "periods/linz",
                "periods/house",
                "2025-02-28",
                "2025-09-10",
                "records/feldweg/commute/2025-03-14",
                "periods/car",
                "assets/hatchback",
            ]
        ],
    ),
    (
        "Which reservation and advance payment relate to Mara’s Berlin trip, and why did she travel?",
        """SELECT ?trip ?purpose ?booking ?payment WHERE {
 <people/mara> p:hasTrip ?trip ; p:hasTransaction ?payment . ?trip p:destination "Berlin"@en ;
 p:travelPurpose ?purpose ; p:travelDeparture ?day . ?booking s:reservationFor ?trip .
 ?payment s:about ?trip ; s:orderDate ?paid . FILTER(?paid < ?day) }""",
        [["berlin", "workshop", "booking", "deposit"]],
    ),
    (
        "Which declared preferences correspond to Mara’s activities and purchases?",
        """SELECT ?pref ?topic ?activity ?purchase WHERE {
 <people/mara> l:hasInterest ?pref ; p:hasTransaction ?purchase .
 ?pref l:preferenceTarget ?topic ; l:preferencePolarity <likes> .
 ?activity s:about ?topic ; s:attendee <people/mara> . ?purchase s:about ?activity }""",
        [
            ["music", "jazz", "concert", "ticket"],
            ["diet", "vegetarian", "meal", "lunch"],
        ],
    ),
]


def rendered(term):
    """Preserve IDs and text. Compare numeric amounts by their decimal values."""
    from rdflib.namespace import XSD

    if isinstance(term, Literal) and term.datatype == XSD.decimal:
        return decimal_text(str(term))
    return str(term).removeprefix(BASE)


def decimal_text(text):
    from decimal import Decimal

    number = Decimal(text)
    if not number.is_finite():
        raise ValueError("Non-finite payment")
    canonical = format(number, "f")
    return canonical.rstrip("0").rstrip(".") if "." in canonical else canonical


def answers(g, query):
    return sorted([[rendered(x) for x in row] for row in g.query(PREFIX + query)])


def assess(g):
    for i, (q, query, expected) in enumerate(CASES, 1):
        actual = answers(g, query)
        yield dict(
            cq=i,
            question=q,
            expected=sorted(expected),
            actual=actual,
            exact=actual == sorted(expected),
            supplemented=i in {7, 11, 12},
        )


def temporal(g, scenario):
    """Test unique reference links, inclusive bounds and payer/organiser independently."""
    periods = {URIRef(BASE + "periods/" + x["id"]): x for x in scenario["periods"]}
    checks = []
    for x in sorted(
        set(g.subjects(RDF.type, SP.Activity)) | set(g.subjects(RDF.type, SP.Payment))
    ):
        day = str(g.value(x, S.startDate) or g.value(x, S.orderDate))
        role = URIRef(BASE + "periods/" + str(x).split("/")[-3])
        facts = periods[role]

        def check(rel, target):
            checks.append(
                dict(
                    record=str(x),
                    field=str(rel),
                    expected=str(target),
                    ok=set(g.objects(x, rel)) == {target},
                )
            )

        check(SP.period, role)
        checks.append(
            dict(
                record=str(x),
                field="date",
                expected="within period",
                ok=facts["start"] <= day <= facts.get("end", "9999-12-31"),
            )
        )
        kind = str(g.value(x, SP.kind))
        if kind in ("review", "salary", "pension"):
            check(
                S.organizer if kind == "review" else S.sender,
                URIRef(BASE + "organisations/" + facts["agent"]),
            )
        if kind == "review":
            check(SP.underRole, role)
        if kind == "commute":
            active = {
                k: v
                for k, v in periods.items()
                if v["owner"] == facts["owner"]
                and v["start"] <= day <= v.get("end", "9999-12-31")
            }
            for k, v in active.items():
                if v["kind"] == "residence":
                    check(SP.atHome, k)
            car = next(
                (
                    k
                    for k, v in active.items()
                    if v["kind"] == "ownership" and v["asset"] == facts.get("vehicle")
                ),
                None,
            )
            if car:
                check(SP.usesVehicle, car)
            else:
                checks.append(
                    dict(
                        record=str(x),
                        field="vehicle",
                        expected="none",
                        ok=not list(g.objects(x, SP.usesVehicle)),
                    )
                )
    return checks


def controls(g):
    """Single deleted evidence edge per question, plus a benign unrelated addition."""
    d = Namespace(BASE)
    edges = [
        (d["periods/feldweg"], SP.roleWorkMode, None),
        (d["people/hanna"], SP.hasEvent, d["records/photos/hobby/2025-03-21"]),
        (d["records/rowing/club/2024-09-17"], SP.period, None),
        (d["records/feldweg/review/2024-07-12/invitation"], S.about, None),
        (d["records/feldweg/commute/2024-08-16/arrival"], SP.visitedPlace, None),
        (d["records/pension/pension/2024-01-25"], S.sender, None),
        (d["clinic-observation"], URIRef("http://www.w3.org/ns/sosa/resultTime"), None),
        (d["records/degree/tutorial/2025-04-08"], SP.duringStudy, None),
        (d["records/feldweg/commute/2025-03-14"], SP.atHome, None),
        (d["periods/house"], SP.asset, None),
        (d.deposit, S.about, None),
        (d.ticket, S.about, None),
    ]
    for i, ((_, query, expected), edge) in enumerate(zip(CASES, edges, strict=True), 1):
        (triple,) = list(g.triples(edge))
        g.remove(triple)
        try:
            detected = answers(g, query) != sorted(expected)
        finally:
            g.add(triple)
        unrelated = (d.unrelated, S.name, Literal("Library"))
        g.add(unrelated)
        try:
            false_alarm = answers(g, query) != sorted(expected)
        finally:
            g.remove(unrelated)
        yield dict(
            cq=i,
            removed=" ".join(x.n3() for x in triple),
            detected=detected,
            false_alarm=false_alarm,
        )


def scenario_tests(out, scenario, shapes):
    """Additional development test after observing the three baseline omissions."""
    from copy import deepcopy

    plan = read(SRC / "experiments/make/observation-plan.json")
    scenarios = [
        ("reference", None, None, None, None),
        ("reading_after_treatment", "readings", "offset", 165, 7),
        ("payment_on_departure", "journeys", "paymentLead", 0, 11),
        ("alternative_preference", "interests", "topic", "opera", 12),
    ]
    baseline = None
    tests = []
    for label, group, field, value, target in scenarios:
        inputs = deepcopy(plan)
        if group is not None:
            inputs[group][0][field] = value
        ds = generate_dataset(dict(scenario, observationPlan=inputs))
        observed = ds.graph(NAMED_GRAPHS["observed_pkg"])
        results = list(assess(observed))
        for result in results:
            result.pop("supplemented")
        if target is None:
            baseline = results
            save(out / "generated.json", results)
            observed.serialize(out / "evidence.ttl", format="turtle")
            ds.serialize(out / "generated.nq", format="nquads")
        changed = [
            r["cq"]
            for r, b in zip(results, baseline, strict=True)
            if r["actual"] != b["actual"]
        ]
        expected = [r["expected"] for r in baseline]
        if target in (7, 11):
            expected[target - 1] = []
        elif target == 12:
            expected[11] = [
                ["diet", "vegetarian", "meal", "lunch"],
                ["music", "opera", "opera-evening", "opera-ticket"],
            ]
        failures = [
            r["cq"]
            for r, key in zip(results, expected, strict=True)
            if r["actual"] != key
        ]
        tests.append(
            dict(
                scenario=label,
                observed_triples=len(observed),
                expected_change=target,
                observed_changes=" ".join(map(str, changed)),
                answers_matching_scenario=len(results) - len(failures),
                failed_cqs=" ".join(map(str, failures)),
                shape_violations=len(findings(observed, shapes)),
            )
        )
    table(out / "variation.csv", tests)
    return tests


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    scenario = read(SRC / "privpkg/timeline/demo.json")
    ds = generate_dataset(scenario)
    g = ds.graph(NAMED_GRAPHS["observed_pkg"])
    shapes = Graph().parse(SRC / "ontology/shapes-timeline.ttl")
    # Include the common trip constraints without applying unrelated full-profile shapes.
    from rdflib.namespace import SH
    core = Graph().parse(SRC / "ontology/shapes.ttl")
    for shape in core.subjects(SH.targetClass, SP.Trip):
        shapes += core.cbd(shape)
    f = findings(g, shapes)
    t = temporal(g, scenario)
    table(out / "periods.csv", t)
    native = list(assess(g))
    save(out / "native.json", native)
    n = len(g)
    g.parse(data=PREFIX + EXTRA, format="turtle")
    rows = list(assess(g))
    save(out / "augmented.json", rows)
    g.serialize(out / "fixture.ttl", format="turtle")
    extra_count = len(g) - n
    variations = scenario_tests(out, scenario, shapes)
    # Mutations and human packets use an independent export of the scenario,
    # never the manually augmented graph.
    g = Graph().parse(out / "evidence.ttl", format="turtle")
    if list(assess(g)) != rows:
        raise ValueError(
            "CQ evidence was changed during generation or Turtle round trip"
        )
    tests = list(controls(g))
    table(out / "controls.csv", tests)
    stats = []
    # Distinguish a missing tutorial link from a wrong but co-temporal enrolment.
    a = URIRef(BASE + "records/degree/tutorial/2025-04-08")
    b = URIRef(BASE + "periods/certificate")
    for test in ["original", "missing", "concurrent", "both", "outside"]:
        changed = Graph() + g
        if test in ["missing", "concurrent", "outside"]:
            changed.remove((a, SP.duringStudy, None))
        if test in ["concurrent", "both"]:
            changed.add((a, SP.duringStudy, b))
        if test == "concurrent":
            changed.set((a, SP.period, b))
        if test == "outside":
            changed.add((a, SP.duringStudy, URIRef(BASE + "periods/nordlicht")))
        stats.append(
            dict(
                case=test,
                shape_violations=len(findings(changed, shapes)),
                exact=answers(changed, CASES[7][1]) == sorted(CASES[7][2]),
            )
        )
    table(out / "tutorials.csv", stats)
    for i, (_, query, _) in enumerate(CASES, 1):
        (out / f"cq{i}.rq").write_text(PREFIX + query)
    for rater in "AB":
        table(
            out / f"cq-review-{rater}.csv",
            [
                dict(
                    cq=r["cq"],
                    question=r["question"],
                    columns=" | ".join(
                        str(v) for v in g.query(PREFIX + CASES[r["cq"] - 1][1]).vars
                    ),
                    answer_and_ids="",
                    reason="",
                )
                for r in rows
            ],
        )
    summary = dict(
        deletions_detected=sum(x["detected"] for x in tests),
        false_alarms=sum(x["false_alarm"] for x in tests),
        generated_triples=variations[0]["observed_triples"],
        generated_exact=variations[0]["answers_matching_scenario"],
        native_triples=n,
        added_triples=extra_count,
        native_exact=sum(x["exact"] for x in native),
        augmented_exact=sum(x["exact"] for x in rows),
        questions=len(rows),
        temporal_checks=len(t),
        temporal_errors=sum(not x["ok"] for x in t),
        records=len({x["record"] for x in t}),
        timeline_violations=f,
    )
    save(out / "summary.json", summary)
    print(summary)


def score_manual(out, files):
    import csv
    import json

    if files[0].samefile(files[1]):
        raise ValueError("Two independent CQ reviews required")
    source = read(out / "generated.json")
    scores = []
    for f in files:
        ratings = list(csv.DictReader(f.open()))
        if sorted(int(r["cq"]) for r in ratings) != list(range(1, 13)):
            raise ValueError("Each CQ needs exactly one answer")
        result = {}
        for row in ratings:
            value = row["answer_and_ids"].strip()
            k = int(row["cq"])
            if not value or not row["reason"].strip():
                raise ValueError("Missing answer or justification")
            if value in ("ambiguous", "insufficient"):
                result[k] = value
                continue
            tuples = json.loads(value)
            if not isinstance(tuples, list) or not all(
                isinstance(t, list) for t in tuples
            ):
                raise ValueError("Use JSON rows of answer values and supporting IDs")
            if k == 6:
                for t in tuples:
                    if len(t) == 5:
                        t[3] = decimal_text(str(t[3]))
            result[k] = (
                "exact" if sorted(tuples) == source[k - 1]["expected"] else "different"
            )
        scores.append(result)
    save(out / "cq-manual.json", scores)
