"""Independently specified answers for the Austrian timeline demonstration.

These assertions use the authored scenario as the reference. No expected answers
are read from the generated triples or computed with the generator's schedulers.
"""
from pathlib import Path
import unittest

from rdflib import Dataset, Graph, Literal, Namespace, URIRef
from rdflib.namespace import XSD

from privpkg.namespaces import NAMED_GRAPHS, PRIVPKG as SP, SCHEMA
from privpkg.timeline import generate, load_scenario


QUERIES = Path(__file__).resolve().parents[1] / "queries" / "competency-v2"
BASE = "https://w3id.org/synthpkg/data/history/austria/"
PERSON = Namespace(BASE + "people/")
PERIOD = Namespace(BASE + "periods/")
ORG = Namespace(BASE + "organisations/")
ASSET = Namespace(BASE + "assets/")
PEOPLE = (PERSON.mara, PERSON.noa, PERSON.lea, PERSON.hanna)


def months(first, last):
    """Inclusive calendar months in the independently specified answer key."""
    return [f"{year}-{month:02d}" for year in range(2023, 2026) for month in range(1, 13)
            if first <= f"{year}-{month:02d}" <= last]


class TestTimelineAnswers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = generate(load_scenario())

    def answers(self, number, graph=None):
        query = (QUERIES / f"cq{number}.rq").read_text(encoding="utf-8")
        dataset = Dataset()
        observed = dataset.graph(NAMED_GRAPHS["observed_pkg"])
        observed += self.graph if graph is None else graph
        rows = []
        for persona in PEOPLE:
            bound = list(dataset.query(query, initBindings={"persona": persona}))
            for row in bound:
                self.assertEqual(row.persona, persona, f"CQ{number} returned another person's records")
            rows.extend(bound)
        self.assertTrue(rows, f"CQ{number} returned no answers")
        return rows

    def test_cq9_review_and_salary_follow_the_role(self):
        rows = self.answers(9)
        roles = {
            PERIOD.nordlicht: (PERSON.mara, ORG.north, "2023-01", "2024-06"),
            PERIOD.feldweg: (PERSON.mara, ORG.field, "2024-07", "2025-12"),
            PERIOD.atelier: (PERSON.hanna, ORG.atelier, "2023-01", "2023-12"),
        }
        self.assertCountEqual([(r.job, str(r.date)[:7]) for r in rows],
                              [(job, m) for job, (_, _, a, b) in roles.items() for m in months(a, b)])
        self.assertEqual(len({r.review for r in rows}), 48)
        self.assertEqual(len({r.payment for r in rows}), 48)
        for r in rows:
            person, employer, _, _ = roles[r.job]
            self.assertEqual((r.persona, r.employer, r.organiser, r.payer),
                             (person, employer, employer, employer))
            self.assertIsInstance(r.payment, URIRef)
            self.assertIsInstance(r.invitation, URIRef)
            self.assertEqual(r.sender, employer)
            self.assertEqual(r.amount.toPython(), {PERIOD.nordlicht: 2480, PERIOD.feldweg: 2880,
                                                  PERIOD.atelier: 2670}[r.job])

    def test_cq10_overlapping_studies_keep_distinct_invitations(self):
        rows = self.answers(10)
        expected = [(PERIOD.degree, m, PERIOD.certificate if "2025-02" <= m <= "2025-05" else None)
                    for m in months("2023-10", "2025-06")]
        expected += [(PERIOD.certificate, m, PERIOD.degree) for m in months("2025-02", "2025-05")]
        self.assertCountEqual([(r.study, str(r.date)[:7], r.otherStudy) for r in rows], expected)
        self.assertEqual({r.persona for r in rows}, {PERSON.noa})
        self.assertEqual(len({r.invitation for r in rows if isinstance(r.invitation, URIRef)}), 25)
        self.assertEqual(len({r.tutorial for r in rows}), 25)
        for r in rows:
            provider = ORG.university if r.study == PERIOD.degree else ORG.institute
            self.assertIn((r.invitation, SCHEMA.sender, provider), self.graph)
            self.assertIn((r.invitation, SCHEMA.recipient, PERSON.noa), self.graph)

    def test_cq11_commute_follows_job_home_and_car_changes(self):
        rows = self.answers(11)
        self.assertEqual({r.persona for r in rows}, {PERSON.mara})
        self.assertCountEqual([str(r.date)[:7] for r in rows], months("2023-01", "2025-12"))
        for r in rows:
            day = str(r.date)
            home = (PERIOD.linz, "Linz") if day < "2025-03-01" else (PERIOD.wels, "Wels")
            job = (PERIOD.nordlicht, "Linz") if day < "2024-07-01" else (PERIOD.feldweg, "Wels")
            travel = ("car", ASSET.hatchback) if "2023-08-15" <= day <= "2025-06-12" else (
                "public transport", None)
            self.assertEqual((r.home, str(r.city)), home)
            self.assertEqual((r.job, str(r.workplace)), job)
            self.assertEqual((str(r.mode), r.car), travel)

    def test_cq12_shared_care(self):
        rows = self.answers(12)
        self.assertCountEqual([str(r.date)[:7] for r in rows], months("2024-11", "2025-12"))
        self.assertEqual({(r.persona, r.dependent, r.coCarer, r.arrangement) for r in rows},
                         {(PERSON.mara, PERSON.lea, PERSON.noa, PERIOD.parenting)})
        self.assertEqual({r.parenting for r in rows}, {Literal(True)})
        self.assertEqual({str(r.since) for r in rows}, {"2024-11-05"})
        self.assertTrue(all(str(r.date) >= "2024-11-05" for r in rows))

    def test_cq13_hobby_continues_after_club_membership_ends(self):
        rows = self.answers(13)
        expected = [("club", PERIOD.rowing, "Rowing", m) for m in months("2023-03", "2024-09")]
        expected += [("hobby", PERIOD.photos, "Film photography", m)
                     for m in months("2023-01", "2025-12")]
        self.assertEqual({r.persona for r in rows}, {PERSON.mara})
        self.assertEqual({(r.club, str(r.since), str(r.until)) for r in rows if r.kind == Literal("club")},
                         {(ORG.club, "2023-03-01", "2024-09-30")})
        self.assertCountEqual([(str(r.kind), r.period, str(r.interest), str(r.date)[:7])
                               for r in rows], expected)

    def test_cq14_treatment_appointments_and_invitations(self):
        rows = self.answers(14)
        self.assertEqual({(r.persona, r.treatment, str(r.start), str(r.end)) for r in rows},
                         {(PERSON.hanna, PERIOD.therapy, "2024-02-01", "2024-06-30")})
        self.assertCountEqual([str(r.date)[:7] for r in rows], months("2024-02", "2024-06"))
        self.assertEqual(len({r.invitation for r in rows if isinstance(r.invitation, URIRef)}), 5)
        self.assertEqual(len({r.appointment for r in rows}), 5)
        for r in rows:
            self.assertIn((r.invitation, SCHEMA.sender, ORG.clinic), self.graph)
            self.assertIn((r.invitation, SCHEMA.recipient, PERSON.hanna), self.graph)

    def test_cq15_pension_begins_after_hannas_employment(self):
        rows = self.answers(15)
        self.assertCountEqual([str(r.date)[:7] for r in rows], months("2024-01", "2025-12"))
        self.assertEqual({(r.persona, r.retirement, str(r.start), r.payer,
                           r.amount.toPython(), str(r.currency)) for r in rows},
                         {(PERSON.hanna, PERIOD.pension, "2024-01-01", ORG.fund, 1890, "EUR")})

    def test_cq16_tenure_and_ownership(self):
        rows = self.answers(16)
        self.assertEqual({r.persona for r in rows}, {PERSON.mara})
        self.assertEqual(len(rows), 2)
        old, new = rows
        self.assertEqual((old.residence, str(old.city), str(old.tenure), str(old.until)),
                         (PERIOD.linz, "Linz", "owner", "2025-02-28"))
        self.assertEqual((old.property, old.ownership), (ASSET.home, PERIOD.house))
        self.assertEqual((new.residence, str(new.city), str(new.tenure), str(new["from"])),
                         (PERIOD.wels, "Wels", "rental", "2025-03-01"))
        self.assertEqual(new.property, ASSET.rental)
        self.assertIsNone(new.ownership)

    def test_cq17_house_retained_after_moving(self):
        rows = self.answers(17)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r.persona, r.property, r.ownership, r.oldHome, r.newHome),
                         (PERSON.mara, ASSET.home, PERIOD.house, PERIOD.linz, PERIOD.wels))
        self.assertEqual((str(r.moveDate), str(r.sold)), ("2025-03-01", "2025-09-10"))

    def test_cq18_car_use_and_sale(self):
        rows = self.answers(18)
        self.assertEqual({(r.persona, r.car, r.ownership, str(r.acquired), str(r.sold)) for r in rows},
                         {(PERSON.mara, ASSET.hatchback, PERIOD.car, "2023-08-15", "2025-06-12")})
        self.assertCountEqual([str(r.date)[:7] for r in rows], months("2023-08", "2025-05"))
        for r in rows:
            self.assertIsInstance(r.activity, URIRef)
            self.assertLessEqual("2023-08-15", str(r.date))
            self.assertLessEqual(str(r.date), "2025-06-12")
            self.assertEqual(r.outsidePeriod, Literal(False))

    def test_cq18_retains_ownership_without_recorded_use(self):
        graph = Graph()
        graph += self.graph
        graph.remove((None, SP.usesVehicle, PERIOD.car))
        rows = self.answers(18, graph)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r.car, r.ownership), (ASSET.hatchback, PERIOD.car))
        self.assertEqual((r.activity, r.date, r.outsidePeriod), (None, None, None))

    def test_cq18_reports_use_outside_the_ownership_period(self):
        graph = Graph()
        graph += self.graph
        expected = {"2023-08-14": True, "2023-08-15": False,
                    "2025-06-12": False, "2025-06-13": True}
        for day in expected:
            trip = URIRef("urn:trip:" + day)
            graph.add((trip, SP.usesVehicle, PERIOD.car))
            graph.add((trip, SCHEMA.startDate, Literal(day, datatype=XSD.date)))
        flags = {str(r.date): r.outsidePeriod.toPython() for r in self.answers(18, graph)
                 if str(r.activity).startswith("urn:trip:")}
        self.assertEqual(flags, expected)
