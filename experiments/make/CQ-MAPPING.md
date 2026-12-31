# Competency question coverage (paper CQ1-CQ12)

## Generated cohort

The main evaluation uses [PKG-100](results/pkg-100-social/). [Coverage by question](results/pkg-100-social/RESULTS.md) reports exact agreement with plans for the scoped checks of CQ1–CQ3, retrieval of relevant evidence for CQ4–CQ11 and preference attribution for CQ12. The cohort has no complete independent answer key for all twelve questions. For queries and scoring see [cohort_cq.py](cohort_cq.py), [cohort_link.py](cohort_link.py), [cohort_preference.py](cohort_preference.py) and [cq12_coverage.py](cq12_coverage.py).

The two human evaluators independently assess the same twelve selected examples from the observed PKG-100 graph. The [assessment protocol](human_review/README.md) describes the scope of the exercise.

## Separate ontology tests

The paper’s twelve questions use their own identifiers. The general SynthPKG catalogue contains eighteen queries. The paper's runner uses the questions, independent answer tuples and SPARQL definitions in [competency.py](journal/competency.py). It exports cq1.rq through cq12.rq, unlabelled evidence, rating forms, and results for each stage. The exported scenario forms are for diagnostics only. Use the PKG-100 forms for the human assessment.

| CQ | Test | Data needed |
|---|---|---|
| 1 | Position, employer and work mode on both sides of the job change | Generated roles, including roleWorkMode |
| 2 | Shared activity and relationship from two calendars | Generated shared photography session |
| 3 | Club participation and an independent hobby after membership ends | Generated rowing and photography records |
| 4 | Records connected to an employer | Generated review, invitation and salary, with a separate contact-day task for the public calendars |
| 5 | Repeated visits and local times | Generated arrival identifiers and times, one row per visit |
| 6 | Who paid what before and after job change and retirement | Generated payments, amounts, payers and governing roles |
| 7 | Treatment and measurements | Readings dated relative to treatment start and end |
| 8 | Tutorials associated with overlapping enrolments | Generated programme, invitation and tutorial, including four targeted mutations |
| 9 | Commuting when home changes | Generated journeys on either side of the move |
| 10 | Residence, ownership and use | Generated sale, residence and vehicle-use periods |
| 11 | Trip, reservation and advance payment | Trip, booking and advance purchase from dates and lead times |
| 12 | Declared preferences and related purchases | Activity and purchase derived by matching topic and preference |

The period-only timeline answers nine questions. The 57 supplied test triples in the fixture demonstrate that the other three queries can work. A separate run starts again from the scenario with [an optional observation plan](observation-plan.json) and generates the evidence for all 12 questions. It uses no test triples. We developed this option after inspecting the original three omissions. This is a regression test, not a held-out evaluation of realism. The three input changes and resulting answer sets are summarised in [variation.csv](results/cq/variation.csv). Each CQ has one scenario-specific test. Coverage of the entire space of possible answers, including arbitrary dates, is not established by one instance. The six checks C1–C6 in the isolated employment example are different tests.
