# PKG-100 coverage and shared events

The cohort contains 100 generated histories for 2024–2026. Each denominator counts applicable people except CQ2, which counts individual shared meetings. The criteria and interpretation are in the [study guide](../../PKG-100.md).

| CQ | Check | Cases meeting the criterion |
|---|---|---:|
| 1 | Position, employer, work arrangement and role ID at selected dates | 82/82 |
| 2 | Shared meetings and colleague links across calendars (meetings) | 154/154 |
| 3 | Hobby and membership names, IDs and periods | 79/79 |
| 4 | Meeting, associated email and salary for the first employer | 66/82 |
| 5 | At least one identified place with a dated visit | 100/100 |
| 6 | Income, payer and amount before and after a job change or retirement | 18/18 |
| 7 | Treatment appointments and a measurement during treatment | 19/19 |
| 8 | Linked course, tutorial and invitation during overlapping enrolments | 12/12 |
| 9 | Commutes before and after a move or employment change | 23/23 |
| 10 | Recorded use for every returned asset | 54/58 |
| 11 | Reservation and payment evidence for every planned trip | 67/68 |
| 12a | Same dietary preference influenced an activity and a purchase | 62/62 |
| 12b | Same entertainment interest influenced an activity and a purchase | 66/88 |

## How to read the results

CQ1–CQ3 test agreement with generation decisions. CQ4–CQ11 test whether the specified evidence is present. CQ12 has two domain-specific criteria. Eligibility depends on the assigned profile and the catalogue, independently of the records generated. The food analysis excludes 38 unrestricted diets. The entertainment analysis excludes 12 profiles whose interests, such as gaming or podcasts, are outside the catalogue. Among eligible people, 62 had a matching food topic and 69 had a matching entertainment topic across an activity and a purchase. Private records confirm a shared preference in 62 and 66 cases respectively.

The [domain analysis](cq12-by-domain.json) is a reanalysis of the frozen release. The original run in coverage-run.json tested the intersection of both domains across all 100 profiles. Its 40/100 measures a different outcome. The underlying graphs, query answers and original audit files are unchanged.

The 102 eligible pairs had 104 periods of overlapping employment. The generator selected 51 periods across 50 distinct pairs. One pair worked together at two different employers. Of the 50 pairs, 46 shared meetings, two communicated only by email or telephone and two had no recorded interaction. In total 56 people shared 113 online and 41 in-person meetings. There were 103 cross-person emails and 27 calls, counting each call once. All 100 observed views passed SHACL after linking. The separate shared-event checks found the required links, platform or workplace evidence and no overlapping commitments in the records examined.

The [paired audit](comparison.json) holds all personal plans, seeds and underlying histories fixed. The previous policy selected 532 online meetings. An audit flagged potential overlaps in 99, including 75 involving the guest and 50 involving the host, with 26 involving both. None of the 154 selected under the frozen settings were flagged. The policies differ in both sampling and eligibility. This comparison does not imply that 99 existing calendar entries were corrected. The only other query change was 41 additional CQ5 visits across 19 people. All eleven person-level coverage rates were unchanged.

The [run record](run-record.json) and separate timing files describe generation and validation. The [release instructions](README.md) reproduce both policies.
