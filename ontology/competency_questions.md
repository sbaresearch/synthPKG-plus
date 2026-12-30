# Ontology test queries (catalogue of 18)

These 18 queries are the ontology test catalogue. They are not the paper's CQ1-CQ12 (see `experiments/make/journal/competency.py`). They specify what a person or an application should be able to
retrieve from a personal knowledge graph. Each question has one executable
[SPARQL query](../queries/competency-v2/), an applicability rule, a description
of the evidence it uses and a reference for checking the answer.

## How to run the queries

Load the observed and background graphs from the evaluation inputs into an RDFLib `Dataset`. All queries read the named graph
`graph:observed_pkg`. T7 also reads `graph:background_kg`, which must contain
the triples in `background_kg.ttl`. Bind `?persona` to the person's IRI for
every query, including when several people share a history.

```python
from pathlib import Path
from rdflib import Dataset, URIRef

def answer(inputs, persona_iri, query_file):
    dataset = Dataset()
    dataset.parse(Path(inputs) / "dataset.nq", format="nquads")
    return list(dataset.query(Path(query_file).read_text(encoding="utf-8"),
                              initBindings={"persona": URIRef(persona_iri)}))
```

The prefixes `synthpkg:` and `graph:` denote `https://w3id.org/synthpkg/`
and `https://w3id.org/synthpkg/graph/`, respectively.

## How to check the answers

Decide applicability from the private profile, persona card or scenario before
inspecting the observed graph. For dated questions, consider the observation
window. Start and end dates are inclusive. An absent end date leaves a period
open. Compare identifiers and dates as well as readable labels where available.

**Profile and scenario references** use facts specified independently of the
query result. For scenarios, record the expected periods, participants and
events before generating the graph. Keep these references outside the graphs
queried by the application. **Record references** check the answer against
individual observed records or another path through the same graph. They can
verify aggregation or agreement between representations but cannot detect
every missing source record.

Report applicability, successful execution, returned rows and agreement with
the reference separately. An empty answer can be correct, for example when a
person sold their previous home before moving. An unbound optional field means
that the query found no matching evidence.

## Questions at a glance

| Subject | Questions |
|---|---|
| Work, home and mobility | T1, T5, T9, T11, T15–T18 |
| Relationships, care and interests | T2, T3, T12, T13 |
| Records across domains | T4, T9–T11, T14 |
| Income, assets and payments | T6, T9, T15–T18 |
| Health and activity | T7, T8, T14 |
| Education and training | T10 |

## Competency questions

### T1: Occupation, employer, working arrangement and home city

> What are the person's occupation, employer, working arrangement and home city?

- **Query** [cq1.rq](../queries/competency-v2/cq1.rq)
- **Applies when** the scenario or private profile specifies a current working arrangement (`synthpkg:workMode`).
- **Evidence** The occupation, career position, working arrangement and home location give one row per available attribute.
- **Reference** Check occupation, affiliation, working arrangement and home city against the profile or scenario at the end of the observation window. An employer may be absent.

### T2: Contacts and their relation to the persona

> Who are the person's contacts, and what is their relationship to each contact?

- **Query** [cq2.rq](../queries/competency-v2/cq2.rq)
- **Applies to** every person.
- **Evidence** Each `synthpkg:PersonalRelationship` links a contact to a relationship type.
- **Reference** Use the declared participants and roles for a linked scenario. For a v1.0 persona, compare contact names and roles with the observed `schema:knows` and `synthpkg:contactRole` links. This check excludes closeness.

### T3: Interests and preferences

> Which interests has the person expressed, and how do they feel about each topic?

- **Query** [cq3.rq](../queries/competency-v2/cq3.rq)
- **Applies when** the scenario or persona card specifies interests.
- **Evidence** The query follows `llmp:hasInterest` and retrieves the topic and polarity of each interest.
- **Reference** Check the declared interests and their polarity against the scenario or card. Separate preference statements fall outside this question.

### T4: Items involving a person, organisation or project

> Which record types refer to each person, organisation or project, and how many records refer to each in total?

- **Query** [cq4.rq](../queries/competency-v2/cq4.rq)
- **Applies to** every person.
- **Evidence** The query groups items linked by `synthpkg:involvesEntity` by entity name and returns distinct item counts and kinds.
- **Reference** Recount distinct items and kinds from the individual observed links. People or organisations with identical names may share a group.

### T5: Places visited, frequency and times

> Which places does the person visit, how often and at what times of day?

- **Query** [cq5.rq](../queries/competency-v2/cq5.rq)
- **Applies when** the scenario or persona card specifies a home location (`llmp:hasHomeLocation`).
- **Evidence** Location visits link places to start times. The visit purpose supplies a label when a place has no name.
- **Reference** For each place label, count observed visits and compare the earliest and latest times of day.

### T6: Monthly income and its change over time

> How much income does the person receive each month, and how does it change over time?

- **Query** [cq6.rq](../queries/competency-v2/cq6.rq)
- **Applies when** the scenario specifies salary or pension payments, or the private profile specifies salary income (`synthpkg:hasSalaryIncome`).
- **Evidence** Transactions marked as income provide a date, amount and currency.
- **Reference** Sum the individual observed income payments separately for each calendar month and currency. Months without records have no reported total.

### T7: Conditions indicated by medications

> Which health conditions might the person's medications indicate?

- **Query** [cq7.rq](../queries/competency-v2/cq7.rq)
- **Applies when** a condition in the private profile has a `synthpkg:treatedBy` link.
- **Evidence** Medication concepts in the observed graph link to possible indications through `synthpkg:indicatesCondition` in the background graph.
- **Reference** Compare the indicated conditions with the private condition list. Report overlap, additional possibilities and missed conditions separately. An indication alone cannot establish a diagnosis.

### T8: Health and activity measurements

> What health and activity measurements are recorded for the person?

- **Query** [cq8.rq](../queries/competency-v2/cq8.rq)
- **Applies when** the private profile includes body weight (`synthpkg:weightKg`).
- **Evidence** Observations provide a measurement type, value, date and, where available, a unit.
- **Reference** For each measurement type and unit, recompute the count, first and last dates, minimum, maximum and mean from the individual observed readings.

### T9: Employment reviews and salary payments

> For each work review, who organised it, who sent the invitation and who paid the salary that month?

- **Query** [cq9.rq](../queries/competency-v2/cq9.rq)
- **Applies when** the scenario schedules a work review.
- **Evidence** The review identifies an employment role and organiser. The invitation refers to the review. Salary payments refer to the same role and calendar month.
- **Reference** Check the role in effect on the review date, employer, organiser, sender, payer and amount against the scenario's employment and payment schedule.

### T10: Tutorials and overlapping enrolments

> When courses overlap, which course and invitation correspond to each tutorial?

- **Query** [cq10.rq](../queries/competency-v2/cq10.rq)
- **Applies when** the scenario schedules a tutorial during an enrolment.
- **Evidence** The tutorial links to a study period and its provider. Other enrolments are selected by the tutorial date.
- **Reference** Check the course, provider, enrolment date and invitation against the study plan. List every other course active on that date, including cases with no overlap.

### T11: Travel between home and work

> Where did the person live and work on each commuting date, and how did they travel?

- **Query** [cq11.rq](../queries/competency-v2/cq11.rq)
- **Applies when** the scenario includes travel between home and work.
- **Evidence** Each commute links to a residence, a job, a travel mode and, where relevant, a vehicle ownership period.
- **Reference** Check the home city, workplace, mode and vehicle against the residence, employment and travel plans in effect on each date.

### T12: Care arrangements and parenting

> When did care begin, who took part and which activities involved parenting?

- **Query** [cq12.rq](../queries/competency-v2/cq12.rq)
- **Applies when** the scenario schedules care for a dependent.
- **Evidence** The care arrangement identifies the dependent, start date, any parenting role and any co-carer. Attendance links identify who participated.
- **Reference** Check the arrangement and each activity against the planned participants and dates. Distinguish a designated co-carer from one who attended.

### T13: Club activities and independent hobbies

> Which activities did the person pursue through a club and which did they pursue independently?

- **Query** [cq13.rq](../queries/competency-v2/cq13.rq)
- **Applies when** the scenario includes club activities or independent hobbies.
- **Evidence** Each activity links to a dated membership or hobby period, its name and any organising club.
- **Reference** Check the activity dates, interest, club and period against the membership and hobby schedules. An independent hobby may continue after membership ends.

### T14: Treatment periods and appointments

> Which appointments and invitations belonged to each course of treatment?

- **Query** [cq14.rq](../queries/competency-v2/cq14.rq)
- **Applies when** the scenario includes a treatment period.
- **Evidence** A treatment period links to dated appointments, which invitations may reference.
- **Reference** Check the period boundaries, appointments and invitations against the treatment plan, including periods with no scheduled appointment.

### T15: Retirement and pension income

> When did the person retire, and which pension payments did they receive?

- **Query** [cq15.rq](../queries/competency-v2/cq15.rq)
- **Applies when** the scenario includes a retirement period.
- **Evidence** Pension transactions identify the retirement period, payment date, payer, amount and currency.
- **Reference** Check the retirement date and each payment against the retirement and pension schedule. A retirement date alone does not imply a payment.

### T16: Residence and housing tenure

> Which homes did the person rent or occupy as an owner, and when did they live in each?

- **Query** [cq16.rq](../queries/competency-v2/cq16.rq)
- **Applies when** the scenario specifies a residence.
- **Evidence** Each residence gives a locality, dates and tenure. A shared property identifier connects it to any overlapping ownership period.
- **Reference** Check each stay and its tenure against the residence plan and the separately specified ownership dates for that property.

### T17: Ownership after moving home

> Which former homes did the person still own when they moved into their next home?

- **Query** [cq17.rq](../queries/competency-v2/cq17.rq)
- **Applies when** the scenario specifies a move from a property the person owned.
- **Evidence** Successive primary residences establish the move date. The previous property's ownership period establishes whether ownership continued.
- **Reference** Compare the next residence's start date with the former home's ownership dates. Expect no match if ownership ended before the move.

### T18: Car ownership and use

> Which cars did the person own, and was any use recorded outside the ownership period?

- **Query** [cq18.rq](../queries/competency-v2/cq18.rq)
- **Applies when** the scenario specifies car ownership, even if the car was never used.
- **Evidence** Each car's ownership period is linked to dated activities that reference that period. The query flags uses outside the interval.
- **Reference** Check the cars and use dates against the ownership and travel plans. The acquisition and sale dates count as days of ownership. A car with no recorded use should appear without a use date or flag.
