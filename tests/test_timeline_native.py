"""Exercise the unmodified SynthPKG competency queries on the Austrian timeline."""
from pathlib import Path
import unittest

from rdflib import Dataset, Namespace, RDF

from privpkg.namespaces import NAMED_GRAPHS, PRIVPKG as SP
from privpkg.timeline import generate_dataset, load_scenario


QUERIES = Path(__file__).resolve().parents[1] / "queries" / "competency-v2"
PERSON = Namespace("https://w3id.org/synthpkg/data/history/austria/people/")
PEOPLE = (PERSON.mara, PERSON.noa, PERSON.lea, PERSON.hanna)


def answers(dataset, number, persona):
    query = (QUERIES / f"cq{number}.rq").read_text(encoding="utf-8")
    return list(dataset.query(query, initBindings={"persona": persona}))


class TestTimelineNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = generate_dataset(load_scenario())
        # A separate store prevents accidental reads of withheld graphs.
        shared = Dataset()
        for key in ("observed_pkg", "background_kg"):
            iri = NAMED_GRAPHS[key]
            target = shared.graph(iri)
            for triple in cls.full.graph(iri):
                target.add(triple)
        cls.by_person = {person: {i: answers(shared, i, person) for i in range(1, 9)}
                         for person in PEOPLE}
        cls.rows = cls.by_person[PERSON.mara]

    def test_transitions_are_private(self):
        observed = self.full.graph(NAMED_GRAPHS["observed_pkg"])
        private = self.full.graph(NAMED_GRAPHS["private_truth"])
        self.assertNotIn((None, RDF.type, SP.Transition), observed)
        self.assertNotIn((None, SP.hasPrivateLifeEvent, None), observed)
        transitions = set(private.subjects(RDF.type, SP.Transition))
        self.assertTrue(transitions.intersection(private.objects(PERSON.mara, SP.hasPrivateLifeEvent)))
        for transition in transitions:
            self.assertNotIn((transition, None, None), observed)
            self.assertNotIn((None, None, transition), observed)

    def test_withholding_private_graphs_preserves_all_answers(self):
        def canonical(rows):
            # SPARQL GROUP_CONCAT does not prescribe an order for item kinds in CQ4.
            return [(r.entity, r.items, tuple(sorted(str(r.kinds).split(", ")))) for r in rows]

        for person, results in self.by_person.items():
            for number, shared in results.items():
                with self.subTest(persona=person, cq=number):
                    full = answers(self.full, number, person)
                    if number == 4:
                        self.assertCountEqual(canonical(shared), canonical(full))
                    else:
                        self.assertCountEqual(shared, full)

    def test_cq1_latest_job_and_residence(self):
        expected = [("Employer", "Feldweg Studio"), ("Occupation", "Lead designer"),
                    ("Home city", "Wels")]
        self.assertCountEqual([(str(r.attribute), str(r.value)) for r in self.rows[1]
                               if str(r.attribute) != "Working arrangement"], expected)

    def test_cq2_care_relationships(self):
        contacts = {(str(r.contact), str(r.relationship)) for r in self.rows[2]}
        self.assertIn(("Noa Berger", "co-carer"), contacts)
        self.assertIn(("Lea Berger", "dependent"), contacts)

    def test_cq3_personal_interest(self):
        interests = {str(r.value).partition(": ")[2] for r in self.rows[3] if str(r.type) == "Interest"}
        self.assertIn("Film photography", interests)

    def test_cq4_involvement_spans_both_employers(self):
        entities = {str(r.entity): set(str(r.kinds).split(", ")) for r in self.rows[4]}
        for name in ("Nordlicht Design", "Feldweg Studio"):
            self.assertIn("event", entities[name])
            self.assertIn("transaction", entities[name])
        self.assertIn("Auen Rowing Club", entities)

    def test_cq5_work_visits(self):
        # Eighteen months at each workplace, with the change in July 2024.
        self.assertCountEqual([(str(r.place), int(r.visits)) for r in self.rows[5]],
                              [("Nordlicht Design (Linz)", 18), ("Feldweg Studio (Wels)", 18)])

    def test_cq6_salary_changes_in_july_and_excludes_asset_sales(self):
        expected = [(f"{year}-{month:02d}", 2480 if (year, month) <= (2024, 6) else 2880, "EUR")
                    for year in range(2023, 2026) for month in range(1, 13)]
        actual = [(str(r.month), r.amount.toPython(), str(r.currency)) for r in self.rows[6]]
        self.assertCountEqual(actual, expected)

    def test_cq6_income_is_scoped_to_the_bound_person(self):
        # The same calendar months contain Mara's salary and Hanna's salary or pension.
        expected = [(f"{year}-{month:02d}", 2670 if year == 2023 else 1890, "EUR")
                    for year in range(2023, 2026) for month in range(1, 13)]
        actual = [(str(r.month), r.amount.toPython(), str(r.currency)) for r in self.by_person[PERSON.hanna][6]]
        self.assertCountEqual(actual, expected)
        for person in (PERSON.noa, PERSON.lea):
            self.assertEqual(self.by_person[person][6], [])

    def test_cq7_and_cq8_no_medication_or_measurement_evidence(self):
        for person, results in self.by_person.items():
            with self.subTest(persona=person):
                self.assertEqual(results[7], [])
                self.assertEqual(results[8], [])
