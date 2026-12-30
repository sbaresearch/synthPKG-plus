"""Populate the four named graphs, and constrain subsequent edits to authored text."""

from datetime import date
from pathlib import Path

from rdflib import RDF, RDFS, XSD, Literal, URIRef
from rdflib.namespace import DCTERMS, FOAF

from privpkg.generator.mentions import AMBIGUOUS, build_aliases, match_mentions
from privpkg.namespaces import LLMP, PROV
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import SCHEMA as S
from privpkg.turtle import serialize_turtle

from .context import SIOC
from .writing import validate_text


def txt(v):
    return Literal(v, lang="en")


def resource(parent, suffix):
    return URIRef(str(parent) + "_" + suffix)


def generate(h, plan, specs, records, model):
    """Persist plan and consequences without letting a writer reschedule events."""
    op, pt, ann = h.obs, h.private, h.ann
    if set(specs) != set(records) or set(specs) != set(h.events):
        raise ValueError("Coverage mismatch")
    base = resource(h.person, "episode_" + h.start.isoformat().replace("-", ""))
    if (base, RDF.type, PROV.Activity) in ann:
        raise ValueError("This window was already written")
    ann.add((base, RDF.type, PROV.Activity))
    ann.add((base, RDFS.label, txt("Episode generation with " + model)))
    h.fields = {}
    h.activity = base
    for i, group in enumerate(plan["projects"], 1):
        ids = [s["id"] for s in group["steps"]]
        project = resource(base, "project_" + str(i))
        goal = resource(project, "goal")
        action = resource(project, "plan")
        # A specific objective is part of the private plan, separate from the
        # two to four long-term goals on the original LLMP identity card.
        pt.add((action, RDF.type, S.PlanAction))
        pt.add((action, S.agent, h.person))
        pt.add((action, S.name, txt(group["name"])))
        pt.add((action, S.description, txt(group["responsibility"])))
        pt.add((action, DCTERMS.description, txt(group["constraint"])))
        pt.add((action, S.object, goal))
        pt.add((goal, RDF.type, LLMP.Goal))
        pt.add((goal, RDFS.label, txt(group["goal"])))
        ann.add((action, PROV.wasGeneratedBy, base))
        work = all(specs[k]["domain"] in ("work", "education") for k in ids)
        if work:
            op.add((project, RDF.type, S.Project))
            op.add((project, S.name, txt(group["name"])))
            ann.add((project, PROV.wasDerivedFrom, action))
        for key in ids:
            row = specs[key]
            if set(records[key]) != set(row["fields"]):
                raise ValueError("Unscheduled artifact")
            event = h.events[key]
            if op.value(event, S.description) is not None:
                raise ValueError(
                    "Refusing to overwrite an existing calendar description"
                )
            step = resource(event, "episode_step")
            pt.add((step, RDF.type, S.Action))
            pt.add((step, S.agent, h.person))
            pt.add((step, S.object, event))
            pt.add((step, DCTERMS.isPartOf, action))
            pt.add((step, S.description, txt(row["purpose"])))
            outcome = resource(step, "outcome")
            pt.add((step, S.result, outcome))
            pt.add((outcome, RDFS.label, txt(row["outcome"])))
            fields = {"note": (event, S.description)}
            if "message" in records[key]:
                if h.mails[key]:
                    mail = h.mails[key][0]
                else:
                    mail = resource(event, "preparation")
                    contact = h.contacts[key][0]
                    op.add((h.person, SP.hasEmailThread, mail))
                    op.add((mail, RDF.type, SIOC.Thread))
                    op.add(
                        (
                            mail,
                            S.dateCreated,
                            Literal(date.fromisoformat(row["email"]["date"])),
                        )
                    )
                    op.add(
                        (mail, S.name, txt("Before " + str(op.value(event, S.name))))
                    )
                    op.add((mail, S.sender, contact))
                    op.add((mail, S.recipient, h.person))
                    op.add((mail, SP.involvesEntity, contact))
                    op.add((mail, S.about, event))
                    op.add(
                        (
                            mail,
                            SP.emailCategory,
                            Literal(
                                "personal" if row["domain"] == "personal" else "work",
                                datatype=XSD.string,
                            ),
                        )
                    )
                    op.add((mail, SP.messageCount, Literal(1)))
                    name = op.value(contact, FOAF.name)
                    if name:
                        op.add((mail, SP.senderName, name))
                    ann.add((mail, PROV.wasDerivedFrom, step))
                    ann.add(
                        (
                            mail,
                            SP.sourceProjection,
                            Literal("communication", datatype=XSD.string),
                        )
                    )
                fields["message"] = (mail, SP.emailBody)
            if "document" in records[key]:
                doc = resource(event, "working_note")
                op.add((h.person, SP.hasDocument, doc))
                op.add((doc, RDF.type, S.DigitalDocument))
                op.add((doc, S.dateModified, Literal(date.fromisoformat(row["date"]))))
                op.add((doc, S.name, txt(group["name"] + " - working notes")))
                op.add((doc, S.about, event))
                op.add(
                    (
                        doc,
                        SP.documentSensitivity,
                        Literal("normal", datatype=XSD.string),
                    )
                )
                ann.add((doc, PROV.wasDerivedFrom, step))
                ann.add(
                    (doc, SP.sourceProjection, Literal("work", datatype=XSD.string))
                )
                fields["document"] = (doc, S.text)
            for record, prop in fields.values():
                if work:
                    op.add((record, SP.involvesEntity, project))
                ann.add((record, DCTERMS.relation, step))
            h.fields[key] = fields
    apply_text(h, records, initial=True)


def apply_text(h, records, initial=False):
    """Only registered field IRIs are writable. Refresh affected mentions only."""
    if set(records) != set(h.fields):
        raise ValueError("Missing activity")
    updates = []
    for key, fields in h.fields.items():
        if set(records[key]) != set(fields):
            raise ValueError("Changed artifact set")
        for field, (subject, pred) in fields.items():
            value = records[key][field]
            validate_text(field, value)
            if str(h.obs.value(subject, pred) or "") != value:
                updates.append((subject, pred, value))
    if not updates:
        return
    g, ann = h.obs, h.ann
    registry = [
        {"uri": u, "name": str(n), "aliases": build_aliases(str(n))}
        for u, n in g.subject_objects(FOAF.name)
    ]
    act = h.activity if initial else resource(h.activity, "refinement")
    if not initial:
        ann.add((act, RDF.type, PROV.Activity))
        ann.add((act, PROV.wasInformedBy, h.activity))
        ann.add((act, RDFS.label, txt("Validated text revision")))
    for subject, pred, value in updates:
        g.set((subject, pred, txt(value)))
        for m in list(ann.subjects(SP.mentionSource, subject)):
            if (m, SP.mentionField, pred) in ann:
                ann.remove((m, None, None))
        fieldnode = resource(subject, "field_" + str(pred).split("/")[-1])
        ann.add((fieldnode, RDF.type, PROV.Entity))
        ann.add((fieldnode, DCTERMS.isPartOf, subject))
        ann.add((fieldnode, DCTERMS.references, pred))
        ann.set((fieldnode, PROV.wasGeneratedBy, act))
        for i, (entity, surface) in enumerate(match_mentions(value, registry)):
            if entity == AMBIGUOUS:
                continue
            mention = resource(fieldnode, "mention_" + str(i))
            for p, o in [
                (RDF.type, SP.Mention),
                (SP.mentionSource, subject),
                (SP.mentionField, pred),
                (SP.mentionsEntity, entity),
                (SP.surfaceForm, Literal(surface, datatype=XSD.string)),
                (SP.mentionMode, Literal("registry-match", datatype=XSD.string)),
            ]:
                ann.add((mention, p, o))


def read_text(h):
    return {
        k: {f: str(h.obs.value(s, p, any=False)) for f, (s, p) in fields.items()}
        for k, fields in h.fields.items()
    }


def save(h, path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    for name, g in [
        ("observed_pkg", h.obs),
        ("private_truth", h.private),
        ("background_kg", h.bg),
        ("benchmark_annotations", h.ann),
    ]:
        serialize_turtle(g, path / (name + ".ttl"))
    lines = sorted(
        line for line in h.ds.serialize(format="nquads").splitlines() if line.strip()
    )
    (path / "dataset.nq").write_text("\n".join(lines) + "\n")
