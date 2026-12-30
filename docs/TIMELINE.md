# SynthPKG+ longitudinal scenarios

This optional extension generates linked records from a dated scenario. The example spans January 2023 to December 2025. Four fictional people share a history of university enrolment, a job change, a move, parenthood, club membership, treatment and retirement. Independent hobbies and ownership of a home and car have their own dates.

## Run locally

From the directory containing `privpkg/`, with Python 3.14 or later and the SynthPKG+ dependencies installed, run

```sh
python -m privpkg.timeline --output histories
python -m unittest discover -s tests -p 'test_timeline*.py'
```

The standalone package needs only RDFLib and pySHACL. Install its dependencies with `python -m pip install -r requirements.txt`. From the full repository the equivalent command is `synthpkg timeline --output histories`. The usual `synthpkg generate` command is unchanged. No model or network call is needed to generate a scenario.

Open `histories/timeline.html` to explore the author view. Select the Linz house ownership bar and compare it with the residence bar. Select the car to see its acquisition, linked trips and sale. The interface includes private transitions and is for authors.

## Use the same graph layout

The complete `dataset.nq` contains the four standard named graphs under the SynthPKG graph namespace. The example represents a linked group of people. All 18 queries use the same person binding and graph names. A shared event keeps one identifier when it appears in the records of multiple people.

| Graph | Content |
|---|---|
| `observed_pkg` | Dated roles and periods, contacts, participation, invitations, transactions, work visits and ownership evidence. |
| `background_kg` | Shared directory of fictional organisations. No medication indications are invented. |
| `private_truth` | Dated point events and their affected periods. |
| `benchmark_annotations` | Question wording and SPARQL for test queries 1–18 (a catalogue that is not the paper's CQ1–CQ12). These are ontology tests. |

Give a system under evaluation **only the files in `inputs/`**. This directory has a two-graph N-Quads dataset and corresponding Turtle files. The full dataset, scenario, viewer, answer tables and private graphs belong to the evaluator. The system can still infer changes from public evidence. The split prevents direct access to private labels and makes no privacy guarantee.

See the [competency questions](../ontology/competency_questions.md). Each numbered question has a matching SPARQL and CSV file. `answers/coverage.csv` reports applicability, execution and row counts per person. Use the independent scenario checks to assess correctness. A nonempty answer alone cannot establish correctness.

## Adapt the example

Copy [demo.json](../privpkg/timeline/demo.json), change the scenario id, dates and periods, and run

```sh
python -m privpkg.timeline --scenario my-case.json --output another-run
```

- Use stable local identifiers for people, organisations, assets and periods. A period has an id, owner, kind, name and start date. End dates are inclusive. Omit an end date for an ongoing period. Observation bounds clip the records generated and leave the underlying periods intact.
- A job specifies an organisation and workplace. A new job at a different employer on the next day is a job change. The current profile reflects the last observation date. The earlier roles remain available. Concurrent study periods keep distinct tutorial and invitation links.
- A residence references a property and a tenure. Owner occupation requires matching ownership. An ownership period can outlast the stay. A vehicle is used for a sampled commute only when assigned to that job and owned on that date. Set purchase or sale amounts explicitly to generate those payments.
- A care arrangement identifies a dependent and optionally a co-carer. Set `parenthood` only for a parenting period. A club or hobby period can explicitly declare an interest. Membership alone does not establish a preference.
- A monthly amount creates a payment on the 25th while the period is active. The example uses sparse monthly activities and illustrative 09:00 workplace arrivals. It does not estimate population frequencies, borrowing, leasing, complete travel patterns or medical trajectories.

The [SynthPKG+ ontology](../ontology/synthpkg.ttl) and [longitudinal SHACL constraints](../ontology/shapes-timeline.ttl) use the existing SynthPKG namespace. This local development build is labelled `1.0+make.dev`. The command validates the longitudinal constraints on the observed graph. The scenario is deterministic and intended for controlled tests. It does not implement a statistical life-course model or measure realism.

## Optional observation plan

A scenario may include an `observationPlan` object. The paper's [example](../experiments/make/observation-plan.json) supplies four lists. The timeline generator derives the dates and links when creating the observed graph.

- `readings` dates a supplied fictional value relative to the start or end of a named treatment. A reading can occur outside treatment. The time alone implies no cause.
- `journeys` supplies the traveller, purpose, departure date, destination, nights, cost and booking and payment lead times in days. Booking precedes or coincides with payment. The generator links both records to the trip.
- `interests` specifies food or entertainment preferences by person and topic.
- `offers` specifies dated activities and prices. The deterministic example selects offers with a matching category and topic, generates attendance and dates the associated purchase using the lead time. It makes no prediction of real purchasing behaviour.

To reproduce the paper's four-person test scenario (Supplement S1) from the repository root, run `python experiments/make/study.py cq runs/cq`. For another scenario add those lists under `observationPlan` before calling `generate_dataset`. Without it, existing period-only inputs produce exactly the same output as before. Individual readings and prices are explicit scenario inputs. They are not sampled from health or expenditure statistics.
