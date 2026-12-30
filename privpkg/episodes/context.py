"""Extract a compact working view for fictional single-person datasets only."""

import re
from datetime import date

from rdflib import RDF, RDFS, SKOS, Dataset, Namespace

from privpkg.generator.main import _KeepBNodeLabels
from privpkg.namespaces import LLMP
from privpkg.namespaces import NAMED_GRAPHS as NG
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import SCHEMA as S

SIOC = Namespace("http://rdfs.org/sioc/ns#")


class History:
    def __init__(self, path, start, end):
        self.ds = Dataset()
        self.ds.parse(str(path), format="nquads", bnode_context=_KeepBNodeLabels())
        self.obs, self.private, self.bg, self.ann = [
            self.ds.graph(NG[n])
            for n in (
                "observed_pkg",
                "private_truth",
                "background_kg",
                "benchmark_annotations",
            )
        ]
        op, pt = self.obs, self.private
        (self.person,) = set(pt.subjects(RDF.type, LLMP.LLMPersona))
        p = self.person
        self.start, self.end = date.fromisoformat(start), date.fromisoformat(end)
        if self.end < self.start:
            raise ValueError("Bad observation window")

        def labels(pred, prop):
            return sorted(
                {str(x) for v in pt.objects(p, pred) for x in pt.objects(v, prop)}
            )

        self.profile = {
            "occupation": labels(LLMP.hasOccupation, S.name),
            "goals": labels(LLMP.hasGoal, RDFS.label),
            "preferences": sorted(
                [
                    str(pt.value(v, LLMP.preferencePolarity)).split("/")[-1]
                    + ": "
                    + str(x)
                    for v in pt.objects(p, LLMP.hasInterest)
                    for t in pt.objects(v, LLMP.preferenceTarget)
                    for x in pt.objects(t, SKOS.prefLabel)
                ]
            ),
            "responsibilities": sorted(map(str, pt.objects(p, LLMP.mustDo))),
        }
        self.events, self.mails, self.contacts, self.rows = {}, {}, {}, []
        events = sorted(
            set(op.subjects(RDF.type, S.Event)),
            key=lambda x: (str(op.value(x, S.startDate)), str(x)),
        )
        tokens = {}
        for event in events:
            st, en = (
                str(op.value(event, S.startDate) or ""),
                str(op.value(event, S.endDate) or ""),
            )
            if not ("T" in st and "T" in en and en > st and start <= st[:10] <= end):
                continue
            others = sorted(set(op.objects(event, S.attendee)) - {p}, key=str)
            if not others:
                continue
            key = f"E{len(self.events) + 1:02d}"
            self.events[key] = event
            self.contacts[key] = others
            label = str(op.value(event, S.name))
            roles = []
            for other in others:
                label = re.sub(r" with [A-Z][a-z]+(?= \(|$)", "", label)
                roles.append(
                    tokens.setdefault(other, "C" + str(len(tokens) + 1))
                    + " "
                    + str(op.value(other, SP.contactRole) or "contact")
                )
            mails = [
                m
                for m in op.subjects(S.about, event)
                if (m, RDF.type, SIOC.Thread) in op
                and start <= str(op.value(m, S.dateCreated))[:10] <= end
            ]
            self.mails[key] = sorted(mails, key=str)
            self.rows.append(
                {
                    "id": key,
                    "date": st[:10],
                    "title": label,
                    "domain": str(op.value(event, SP.eventCategory) or "other"),
                    "roles": roles,
                    "mode": str(op.value(event, SP.meetingMode) or "unspecified"),
                }
            )
        if not self.rows:
            raise ValueError("No shared timed activities in window")
