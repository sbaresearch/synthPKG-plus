# Measurements for the paper

The [PKG-100 results](pkg-100-social/) cover 100 fictional Austrian histories and 154 shared meetings across 46 pairs. See [the twelve CQ results](pkg-100-social/RESULTS.md) for the units, applicable cases and distinction between visible topic matches and privately confirmed preferences.



The [development comparison](matched/README.md) is separate from the six-person (twelve histories) PKG-6×4 study.

The [travel comparison](conditional-travel/README.md) reports paired results by country, a randomised comparison and a simpler adjustment based only on domestic versus foreign travel.

| Question | Evidence | Result |
|---|---|---|
| How do moves and employment transitions affect daily routines? | [Three-year results](longitudinal/summary.json) and [reproduction guide](../LONGITUDINAL.md) | All six final graphs conformed to SHACL. All twelve transitions preserved earlier audited records. The paired comparisons show changes to commuting, appointments and income across the same dates. |
| Can the generator cover the selected domains? | domains.json | Across three Austrian profiles, all 17 domains produce observed or private facts. Observed coverage alone is lower. |
| Can the graph answer the 12 questions with the right evidence? | cq/native.json and cq/augmented.json | 9/12 on the period-only graph. Supplying 57 test triples covers CQ7, CQ11 and CQ12. A separate run from the optional observation plan generates all 12 answers and supporting IDs without injected RDF. See cq/generated.json and cq/variation.csv. |
| Do the answers respond to changes? | cq/variation.csv | Moving the reading beyond treatment, paying on departure and changing the music preference each changed only the intended CQ. These are development tests. |
| Can deletion escape detection? | cq/controls.csv | All 12 targeted removals changed the expected answers. No unrelated addition changed an answer. These are unit cases, not population estimates. |
| Can a shape pass with a wrong relationship? | cq/tutorials.csv | The alternative active enrolment passes SHACL but fails the evidence test. The additional link fails SHACL but the query still returns its expected rows. |
| What does sharing absences change? | schedule/measurements.csv | With blocking, 0/20 histories contain a local meeting during travel. Without shared blocks, 16/20 histories have at least one, with 83 conflicting pairs. |
| Which checks transfer? | external/ | Shared constraints pass on 84 and 196 entries. The overlap screen flags 0/13 and 14/52 eligible pairs. The date query returns messages in 4/16 and 7/11 unique contact-day cases. No human precision or preference estimates are available. |
| What happened in the development pilot? | paired/ | One January 2026 pilot, 29 S and 19 P records. S had no shape violations. P lacked two meeting–visit links. Both batches were rejected. No behavioural flags were eligible for repair. |
| Does the fixed-calendar text pilot repair the day references? | ../reference/edits.csv and usage.csv | Both prompts leave 3/3 erroneous day references. The date-aware prompt elicited all three proposed corrections but none was accepted. |

The implementation uses RDFLib 7.6.0 and pySHACL 0.31.0. ROBOT 1.9.10 with HermiT checked the ontology and imports on 25 December 2026. The numbers come from the `scripts/reproduce/ontology.sh` path, which downloads the pinned ROBOT 1.9.10 JAR (SHA-256 verified). The Docker script `scripts/run_ontology_checks_docker.sh` alone pins ROBOT 1.9.8 and is used with the 1.9.10 JAR through `ROBOT_JAR`. The annual runtime figures in ../reference/timing.csv exclude profile construction, LLM calls and validation. The release includes measured extracts, deliberately constructed scenarios, synthetic model replies and travel survey inputs. Obtain P-ContextBench separately from the pinned upstream revision.

The paper's human assessment is described in [`../human_review/`](../human_review/README.md); its inputs are withheld. No human scores have been imputed here. An undefined denominator remains undefined. Read the number of eligible pairs alongside every diagnostic.
