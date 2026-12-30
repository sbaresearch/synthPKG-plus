"""Generate dated RDF records from independently specified circumstances."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from rdflib import Dataset, Graph, Literal, Namespace, RDF, URIRef
from rdflib.namespace import FOAF

from privpkg.namespaces import DATA_ROOT, LLMP, NAMED_GRAPHS, PRIVPKG as SP, SCHEMA as S
from .model import MONTHLY, check, query_paths

SIOC = Namespace("http://rdfs.org/sioc/ns#")
DAY = timedelta(days=1)

TYPES = {"job": S.EmployeeRole, "study": SP.EducationPhase, "residence": SP.HousingPhase,
         "care": SP.CareArrangement, "club": SP.ClubMembership, "hobby": SP.HobbyPeriod,
         "treatment": SP.TreatmentPeriod, "retirement": SP.RetirementPeriod, "ownership": SP.Ownership}
STARTS = {"job": "job_start", "study": "enrol", "residence": "residence_start",
          "care": "care_start", "club": "join_club", "hobby": "hobby_start",
          "treatment": "treatment_start", "retirement": "retire", "ownership": "acquire"}
# Sparse monthly observations. Weekend work, study and clinical visits move to Friday.
SAMPLES = {"job": ("review", 12), "study": ("tutorial", 8), "club": ("club", 17),
           "hobby": ("hobby", 21), "treatment": ("appointment", 10), "care": ("care", 14)}


def _dates(first, last, day, weekdays=False):
    for year in range(first.year, last.year + 1):
        for month in range(1, 13):
            d = date(year, month, day)
            if weekdays:
                d -= DAY * max(0, d.weekday() - 4)
            if first <= d <= last:
                yield d


class _History:
    def __init__(self, data):
        self.start, self.end, self.periods = check(data)
        self.data = data
        self.base = DATA_ROOT + "history/" + data["id"] + "/"
        self.dataset = Dataset()
        self.graph = self.dataset.graph(NAMED_GRAPHS["observed_pkg"])
        self.private = self.dataset.graph(NAMED_GRAPHS["private_truth"])
        self.background = self.dataset.graph(NAMED_GRAPHS["background_kg"])
        self.annotations = self.dataset.graph(NAMED_GRAPHS["benchmark_annotations"])
        for prefix, ns in (("synthpkg", SP), ("schema", S), ("llmp", LLMP),
                           ("sioc", SIOC), ("foaf", FOAF)):
            self.dataset.bind(prefix, ns)
        self.visible = [p for p in self.periods if p.start <= self.end and p.last >= self.start]

    def iri(self, group, key):
        return URIRef(f"{self.base}{group}/{key}")

    def add(self, node, *pairs):
        for prop, val in pairs:
            if val is not None:
                obj = val if isinstance(val, URIRef) else Literal(val)
                self.graph.add((node, prop, obj))

    def entities(self):
        self.add(URIRef(self.base), (RDF.type, SP.History), (S.startDate, self.start), (S.endDate, self.end))
        seen = {p.data[k] for p in self.visible
                for k in ("owner", "participant", "dependent", "coCarer") if k in p.data}
        for key, name in self.data["people"].items():
            if key not in seen:
                continue
            self.add(self.iri("people", key), (RDF.type, FOAF.Person), (RDF.type, LLMP.LLMPersona),
                     (FOAF.name, name), (S.name, name))
        for key, name in self.data["organisations"].items():
            org = self.iri("organisations", key)
            self.background.add((org, RDF.type, S.Organization))
            self.background.add((org, S.name, Literal(name)))
            if any(p.data.get("agent") == key for p in self.visible):
                self.add(org, (RDF.type, S.Organization), (S.name, name))
        for key, asset in self.data["assets"].items():
            if not any(p.data.get("asset") == key for p in self.visible):
                continue
            self.add(self.iri("assets", key), (RDF.type, S.House if asset["kind"] == "property" else S.Car),
                     (S.name, asset["name"]), (S.addressLocality, asset.get("city")))

    def period(self, p):
        node = self.iri("periods", p.id)
        owner = self.iri("people", p.owner)
        self.add(node, (RDF.type, SP.Period), (RDF.type, TYPES[p.kind]), (SP.kind, p.kind),
                 (SP.owner, owner), (S.name, p.name), (S.startDate, p.start), (S.endDate, p.end))
        for key, group in (("agent", "organisations"), ("asset", "assets"), ("dependent", "people"),
                           ("coCarer", "people"), ("participant", "people")):
            if key in p.data:
                self.add(node, (SP[key], self.iri(group, p.data[key])))
        if p.kind == "care" and p.data.get("parenthood"):
            self.add(node, (RDF.type, SP.Parenting))
        if p.kind == "job":
            self.add(owner, (SP.hasEmploymentRole, node))
            self.add(node, (S.employee, owner), (S.worksFor, self.iri("organisations", p.data["agent"])),
                     (SP.workplace, p.data["workplace"]), (SP.roleWorkMode, p.data.get("workMode")))
        elif p.kind == "study":
            self.add(owner, (LLMP.hasEducationTrainingEvent, node))
            self.add(node, (S.provider, self.data["organisations"][p.data["agent"]]))
        elif p.kind == "residence":
            self.add(owner, (LLMP.hasResidenceEvent, node))
            self.add(node, (S.addressLocality, self.data["assets"][p.data["asset"]]["city"]),
                     (SP.housingTenure, p.data["tenure"]))

    def phases(self):
        # Split the observed work/home configuration, never the underlying roles.
        for person in self.data["people"]:
            sources = [p for p in self.visible if p.owner == person
                       and p.kind in ("job", "residence", "retirement")]
            cuts = {max(self.start, p.start) for p in sources}
            cuts.update(p.end + DAY for p in sources if p.end and p.end < self.end)
            ordered = sorted(cuts)
            number = 0
            for index, first in enumerate(ordered):
                active = [p for p in sources if p.covers(first)]
                if not active:
                    continue
                number += 1
                last = ordered[index + 1] - DAY if index + 1 < len(ordered) else self.end
                phase = self.iri("phases", f"{person}/{first}")
                self.add(self.iri("people", person), (LLMP.hasLifeEvent, phase))
                self.add(phase, (RDF.type, SP.LifePhase), (SP.phaseOrdinal, number),
                         (S.startDate, first), (S.endDate, last))
                for p in active:
                    period = self.iri("periods", p.id)
                    self.add(phase, (SP.sourcePeriod, period))
                    if p.kind == "job" and p.start == first:
                        self.add(period, (SP.introducedIn, phase))

    def record(self, p, kind, day, category):
        node = self.iri("records", f"{p.id}/{kind}/{day}")
        label = kind.replace("_", " ").capitalize() + " · " + p.name
        self.add(node, (RDF.type, category), (SP.period, self.iri("periods", p.id)),
                 (S.name, label), (SP.kind, kind))
        if "asset" in p.data:
            self.add(node, (SP.asset, self.iri("assets", p.data["asset"])))
        return node

    def transition(self, p, kind, day):
        # The point event is the private reference. Only its consequences are observed.
        node = self.iri("transitions", f"{p.id}/{kind}/{day}")
        owner = self.iri("people", p.owner)
        self.private.add((owner, SP.hasPrivateLifeEvent, node))
        for predicate, value in ((RDF.type, SP.LifeEvent), (RDF.type, SP.Transition),
                                 (SP.lifeEventType, Literal("relocation" if kind == "move" else kind)),
                                 (SP.lifeEventDate, Literal(day)), (SP.kind, Literal(kind)),
                                 (SP.affectedPeriod, self.iri("periods", p.id)),
                                 (S.name, Literal(kind.replace("_", " ").capitalize() + " · " + p.name))):
            self.private.add((node, predicate, value))

    def activity(self, p, kind, day):
        event = self.record(p, kind, day, SP.Activity)
        self.add(event, (RDF.type, S.Event), (S.startDate, day))
        for key in ("owner", "coCarer", "dependent", "participant"):
            if key in p.data and (key != "participant" or kind != "commute"):
                person = self.iri("people", p.data[key])
                self.add(event, (S.attendee, person))
                if key != "dependent":
                    self.add(person, (SP.hasEvent, event))
        if kind == "review":
            self.add(event, (RDF.type, SP.InternalReview), (SP.underRole, self.iri("periods", p.id)))
        if kind == "tutorial":
            self.add(event, (RDF.type, SP.RequiredTutorial), (SP.duringStudy, self.iri("periods", p.id)))
        if kind in ("review", "tutorial", "appointment", "club"):
            org = self.iri("organisations", p.data["agent"])
            self.add(event, (S.organizer, org))
            invite = URIRef(f"{event}/invitation")
            sent = max(self.start, p.start, day - 4 * DAY)
            self.add(invite, (RDF.type, SIOC.Thread), (RDF.type, SP.Invitation), (S.about, event),
                     (S.sender, org), (S.recipient, self.iri("people", p.owner)), (S.dateCreated, sent),
                     (S.name, "Invitation · " + p.name))
        return event

    def payment(self, p, kind, day, amount):
        tx = self.record(p, kind, day, SP.Payment)
        owner, org = self.iri("people", p.owner), self.iri("organisations", p.data["agent"])
        incoming = kind in ("salary", "pension", "sale")
        self.add(owner, (SP.hasTransaction, tx))
        self.add(tx, (RDF.type, SP.Transaction), (SP.transactionCategory, kind),
                 (SP.incomeTransaction, kind in ("salary", "pension")), (S.sender, org if incoming else owner),
                 (S.recipient, owner if incoming else org), (S.orderDate, day),
                 (S.price, Decimal(str(amount))), (S.priceCurrency, self.data["currency"]))

    def commute(self, job, day):
        active = [p for p in self.visible if p.owner == job.owner and p.covers(day)]
        home = next((p for p in active if p.kind == "residence"), None)
        if not home:
            return
        title = next((p for p in active if p.kind == "ownership"
                      and p.data["asset"] == job.data.get("vehicle")), None)
        trip = self.activity(job, "commute", day)
        self.add(trip, (SP.atHome, self.iri("periods", home.id)),
                 (SP.mode, "car" if title else "public transport"))
        if title:
            self.add(trip, (SP.usesVehicle, self.iri("periods", title.id)))

    def records(self, p):
        first, last = max(self.start, p.start), min(self.end, p.last)
        if first == p.start:
            kind = STARTS[p.kind]
            if p.data.get("parenthood"):
                kind = "parenthood"
            if p.kind in ("job", "residence"):
                key = "agent" if p.kind == "job" else "asset"
                if any(q.owner == p.owner and q.kind == p.kind and q.end
                       and (p.start - q.end).days == 1 and q.data[key] != p.data[key]
                       for q in self.periods):
                    kind = "job_change" if p.kind == "job" else "move"
            self.transition(p, kind, first)
            if "purchase" in p.data:
                self.payment(p, "purchase", first, p.data["purchase"])
        if p.end == last and p.kind == "ownership":
            self.transition(p, "ownership_end", last)
            if "sale" in p.data:
                self.payment(p, "sale", last, p.data["sale"])
        if p.kind in SAMPLES:
            kind, day = SAMPLES[p.kind]
            for d in _dates(first, last, day, p.kind in ("job", "study", "treatment")):
                self.activity(p, kind, d)
        if p.kind == "job" and p.data.get("workMode") != "remote":
            for d in _dates(first, last, 16, weekdays=True):
                self.commute(p, d)
        if "monthly" in p.data:
            for d in _dates(first, last, 25):
                self.payment(p, MONTHLY[p.kind], d, p.data["monthly"])


def generate_dataset(scenario: dict) -> Dataset:
    """Return a linked cohort using the four SynthPKG named graphs."""
    from .consumer import project
    h = _History(scenario)
    h.entities()
    for period in h.visible:
        h.period(period)
        h.records(period)
    h.phases()
    project(h)
    if "observationPlan" in scenario:
        from .observations import populate
        populate(h, scenario["observationPlan"])
    for path in query_paths():
        query = path.read_text(encoding="utf-8")
        item = h.iri("questions", path.stem)
        h.annotations.add((item, RDF.type, SP.CompetencyQuestion))
        h.annotations.add((item, SP.nlQuestion, Literal(query.splitlines()[0].split(": ", 1)[-1], lang="en")))
        h.annotations.add((item, SP.sparqlQuery, Literal(query)))
        h.annotations.add((item, SP.answerType, Literal("list")))
    return h.dataset


def generate(scenario: dict) -> Graph:
    """Return just the observed records. Use generate_dataset for the named graphs."""
    return generate_dataset(scenario).graph(NAMED_GRAPHS["observed_pkg"])
