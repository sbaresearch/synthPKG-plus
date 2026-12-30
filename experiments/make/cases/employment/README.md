# A change of employer and a later move

Mara Kern changes employer on 1 July 2024 and moves home on 1 March 2025. The same job continues through the move. An invitation from a former colleague provides a control for revision scope. All names, dates, locations, salaries and activities belong to a fictional scenario. Three RDF files encode alternative edits to **one** person's records.

## Reproduce

Use Python 3.10 or later in an isolated environment with assertions enabled. Run the following in this directory.

    python3 -m pip install -r requirements.txt
    python3 -B reproduce.py

The second command works offline. It generates and reparses the three Turtle files, executes six SPARQL queries on each, checks the answers and evidence identifiers, validates the local SHACL constraint, runs three isolated faults and writes results.json. It exits with an assertion failure on a discrepancy. Turtle ordering can vary. Compare parsed triples and the JSON results.

## What changes over three years

| Inclusive observation dates | Employer | City | Monthly pay, EUR | Months |
|---|---|---|---:|---:|
| 1 Jan 2023 – 30 Jun 2024 | Nordlicht | Linz | 3,000 | 18 |
| 1 Jul 2024 – 28 Feb 2025 | Feldweg | Linz | 3,300 | 8 |
| 1 Mar 2025 – 31 Dec 2025 | Feldweg | Wels | 3,300 | 10 |

Each month has one internal meeting, its invitation thread and one salary payment. Endpoints at the observation limits describe the visible period. They do not assert that a tenancy or job ended on 31 December 2025. The two employment roles and two housing intervals have three nonempty intersections. Deriving these intersections avoids inventing another job change when only the home changes.

## Vocabulary and proposed change

This focused RDF example follows [the SynthPKG v1.0 ontology](https://github.com/sbaresearch/synthPKG/blob/92b2e0fd6d33e7ac63bcd33fde01d062477c14dc/ontology/synthpkg.ttl) and the patterns in [phases.py](https://github.com/sbaresearch/synthPKG/blob/92b2e0fd6d33e7ac63bcd33fde01d062477c14dc/privpkg/generator/phases.py). It does not modify the released generator. These graphs isolate the relevant fields and omit unrelated parts of a full persona.

- Existing terms include llmp:hasLifeEvent and sp:LifePhase, sp:phaseOrdinal, sp:phaseType, sp:hasEmploymentRole and schema:EmployeeRole, llmp:hasResidenceEvent and sp:HousingPhase. Dated intervals use schema:startDate and schema:endDate. The three phase types are initial, post_job_change and post_relocation. Each role points to its phase of introduction with sp:introducedIn. A role can span subsequent phases.
- The salary projection uses sp:hasTransaction and sp:Transaction. The calendar uses sp:hasEvent. Each sioc:Thread references its meeting through schema:about. Contacts use sp:PersonalRelationship with dated bounds. Prefix sp denotes https://w3id.org/synthpkg/ and llmp denotes https://w3id.org/llm-persona#.
- One **local** object property, case:underRole in profile.ttl, records the role under which the calendar owner attends a particular internal meeting. This makes the role assignment explicit and auditable independently of the invitation text. The property is a proposed addition. Dates suffice to reconstruct the active role in this single-employer example. The example does not test concurrent jobs.
- The local SHACL-SPARQL rule targets the stipulated internal team reviews and checks for one linked role owned by Mara, active on the meeting date and consistent with the organiser. The test assumes one organiser per internal review. Other meetings are outside this rule. The constraint uses the fixed meeting title to identify the review series. This is a case-specific test, separate from a release-wide validation or OWL consistency check.

## Competency questions and evidence

The local labels C1–C6 refer to this example only. The queries are standalone files under queries/. The separately authored expected.json key lists complete answer rows for dated.ttl in SELECT column order, including the local identifiers of supporting records. Row comparison ignores order and retains multiplicity.

| ID | Question | Expected evidence |
|---|---|---|
| C1 | Where did Mara live and who employed her immediately before and on each change date? | Four dates with corresponding residence and role IDs. Only one of the two facts changes at either boundary. |
| C2 | During which periods did the employer and city remain unchanged? | The three intervals above, derived from the role and housing dates and compared separately with the three phase nodes. |
| C3 | Who paid Mara in June and July 2024 and by how much did the payment change? | Nordlicht and Feldweg, EUR 3,000 and EUR 3,300, a EUR 300 increase, and both payment IDs. |
| C4 | Who sent the invitations immediately before and after the switch, and which employer organised each meeting? | Ines for Nordlicht in June and Tom for Feldweg in July, with both event, thread and role IDs. |
| C5 | Which review invitations name an employer other than the one active on the meeting date? | No discrepancies in dated.ttl. In the other versions the 18 affected meetings, threads, roles and intended employers must match exactly. |
| C6 | Which personal meeting with a former colleague occurred after their working relationship ended, and who sent its invitation? | Lunch with Ines on 23 July 2024. The invitation from Ines still mentions the Nordlicht project. |

## Results and limits

| Edit | Wrong names before 1 July 2024 | Wrong names from 1 July 2024 | Correct sender and thread pairs | Local role violations |
|---|---:|---:|---:|---:|
| original.ttl, initial employer throughout | 0/18 | 18/18 | 36/36 | 0 |
| global.ttl, latest employer throughout | 18/18 | 0/18 | 36/36 | 0 |
| dated.ttl, employer checked at meeting date | 0/18 | 0/18 | 36/36 | 0 |

All six queries match the key for the dated case. The controlled labels follow a fixed format. C5 compares the employer prefix with the role active at the meeting date. This content test detects discrepancies missed by the structural role constraint. None of the three variants changes the personal lunch invitation.

Three separate edits to the June 2024 review introduce an incorrect organiser, a role outside its dates or a missing role link. Each triggers the local constraint for that meeting. With the incorrect organiser, simply copying the organiser introduces one wrong subject. The rule that checks the role abstains for that invitation and preserves the correct June subject. The organiser remains wrong in the graph.

The case uses a fixed schedule and deterministic edits to invitation subjects. It establishes how a local temporal constraint and the query answers behave under specified changes. It provides no estimates of population realism, generation quality or LLM effectiveness. Keep it separate from one-year experimental samples and human ratings.
