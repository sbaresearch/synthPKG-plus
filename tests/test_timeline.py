"""Chronology, negative controls and public/private export tests."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pyshacl import validate
from rdflib import Dataset, Graph, Literal, Namespace, RDF
from privpkg.namespaces import NAMED_GRAPHS, PRIVPKG as SP, SCHEMA as S
from privpkg.timeline import generate, generate_dataset, load_scenario
from privpkg.timeline.cli import export
from privpkg.timeline.model import SHAPES, query_paths

BASE = "https://w3id.org/synthpkg/data/history/austria/"
PERIOD = Namespace(BASE + "periods/")


def get(data, key):
    return next(p for p in data["periods"] if p["id"] == key)


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.data = load_scenario()

    def test_seven_changes(self):
        ds = generate_dataset(self.data)
        private = ds.graph(NAMED_GRAPHS["private_truth"])
        changes = {(str(private.value(t, SP.lifeEventType)), str(private.value(t, SP.lifeEventDate)))
                   for t in private.subjects(RDF.type, SP.LifeEvent)}
        self.assertTrue({("enrol", "2023-10-01"), ("job_change", "2024-07-01"),
                         ("relocation", "2025-03-01"), ("parenthood", "2024-11-05"),
                         ("join_club", "2023-03-01"), ("treatment_start", "2024-02-01"),
                         ("retire", "2024-01-01")} <= changes)

    def test_moving_does_not_replace_a_job(self):
        g = generate(self.data)
        phases = sorted((str(g.value(x, S.startDate)), str(g.value(x, S.endDate)))
                        for x in g.subjects(SP.sourcePeriod, PERIOD.feldweg))
        self.assertEqual(phases, [("2024-07-01", "2025-02-28"), ("2025-03-01", "2025-12-31")])
        self.assertIsNone(g.value(PERIOD.feldweg, S.endDate))

    def test_shared_event_has_one_identifier(self):
        g = generate(self.data)
        activity = next(g.subjects(SP.period, PERIOD.parenting))
        people = Namespace(BASE + "people/")
        self.assertEqual(set(g.subjects(SP.hasEvent, activity)), {people.mara, people.noa})
        self.assertEqual(set(g.objects(activity, S.attendee)), {people.mara, people.noa, people.lea})

    def test_clipping_neither_invents_nor_moves_a_sale(self):
        self.data.update(start="2024-01-01", end="2025-05-31")
        g = generate(self.data)
        self.assertFalse(any(g.subjects(SP.kind, Literal("purchase"))))
        self.assertFalse(any(g.subjects(SP.kind, Literal("sale"))))
        self.assertTrue(all(date(2024, 1, 1) <= g.value(e, S.startDate).toPython() <= date(2025, 5, 31)
                            for e in g.subjects(RDF.type, SP.Activity)))

    def test_an_owned_car_can_go_unused(self):
        for key in ("nordlicht", "feldweg"):
            del get(self.data, key)["vehicle"]
        g = generate(self.data)
        self.assertIn((PERIOD.car, RDF.type, SP.Ownership), g)
        self.assertFalse(any(g.subjects(SP.usesVehicle, PERIOD.car)))

    def test_change_in_vehicle_use_leaves_earlier_records_intact(self):
        original = generate(self.data)
        get(self.data, "car")["end"] = "2024-12-31"
        changed = generate(self.data)
        before = {s for s in original.subjects(SP.period, PERIOD.nordlicht)}
        self.assertTrue(before)
        for s in before:
            self.assertEqual(set(original.predicate_objects(s)), set(changed.predicate_objects(s)))
        self.assertLess(len(set(changed.subjects(SP.usesVehicle, PERIOD.car))),
                        len(set(original.subjects(SP.usesVehicle, PERIOD.car))))

    def test_invalid_facts_are_rejected(self):
        for key, fields in [("linz", {"end": "2025-03-01"}), ("house", {"end": "2025-01-31"}),
                            ("therapy", {"end": "2023-12-01"}), ("linz", {"asset": "hatchback"}),
                            ("car", {"asset": "unknown"}), ("parenting", {"coCarer": "lea"}),
                            ("car", {"sale": -1}), ("degree", {"agent": "unknown"})]:
            with self.subTest(key=key, fields=fields), self.assertRaises(ValueError):
                data = load_scenario()
                get(data, key).update(fields)
                generate(data)

    def test_invalid_reference_is_detected(self):
        g = generate(self.data)
        trip = max(g.subjects(SP.kind, Literal("commute")), key=lambda e: g.value(e, S.startDate))
        g.add((trip, SP.usesVehicle, PERIOD.car))
        valid, _, report = validate(g, shacl_graph=Graph().parse(SHAPES))
        self.assertFalse(valid)
        self.assertIn("outside a referenced period", report)

    def test_round_trip_and_answer_key_isolation(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "case"
            report = export(out)
            full, public = Dataset(), Dataset()
            full.parse(out / "dataset.nq", format="nquads")
            public.parse(out / "inputs" / "dataset.nq", format="nquads")
            self.assertEqual(len(report["query_rows"]), 18)
            for key, size in report["graph_sizes"].items():
                name = NAMED_GRAPHS[key]
                self.assertEqual(len(full.graph(name)), size)
                if key in ("observed_pkg", "background_kg"):
                    self.assertEqual(set(public.graph(name)), set(full.graph(name)))
                else:
                    self.assertFalse(len(public.graph(name)))
            for path in query_paths()[8:]:
                query = path.read_text(encoding="utf-8")
                rows = list(public.query(query))
                self.assertCountEqual(rows, list(full.query(query)))
                self.assertEqual(len(rows), report["query_rows"][path.stem])
            with self.assertRaises(ValueError):
                export(out)
