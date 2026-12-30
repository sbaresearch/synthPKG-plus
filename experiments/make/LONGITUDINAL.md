# Three years of ordinary SynthPKG+ records with dated changes

This experiment uses six synthetic people and the regular rule-based domain generators. Each profile covers 1 January 2024 through 31 December 2026. Each has a move and a change of job, entry into employment or retirement. The study inputs and seeds are in [config/longitudinal.yaml](config/longitudinal.yaml).

## Reproduce the run

Use the repository root with its SynthPKG+ dependencies installed. The recorded run used Python 3.14.0, RDFLib 7.6.0, pySHACL 0.31.0 and Faker 40.83.0. No API credentials, LLM or location downloads are needed.

```sh
export PYTHONPATH="$PWD:$PWD/experiments/make"
export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
python experiments/make/longitudinal_run.py runs/three-year
python experiments/make/longitudinal_audit.py runs/three-year
python experiments/make/longitudinal_summary.py runs/three-year > runs/three-year/summary.json
diff -u experiments/make/results/longitudinal/summary.json runs/three-year/summary.json   # informative only, see below
python -m pytest -q experiments/make/test_longitudinal.py experiments/make/test_longitudinal_config.py
```

Append `--cases 3 --workers 1` to both generation and audit commands for the French parent alone. The summary uses the histories in the output directory. Comparison against the published summary requires the full six-person configuration, and even then the diff is not empty: the reference was recorded with an earlier generator version (Python 3.14.0), and the current code differs in counts such as observed triples and commute arrivals and in newer fields. Treat the diff as informative; the reference is the frozen published result, not a byte-for-byte regression target. Use a fresh output directory for each run. Allow about 0.5 GB uncompressed for all 18 datasets.

The [reference summary](results/longitudinal/summary.json) gives the underlying measurements. Each pair in `without_and_with` compares the same dates without and with the indicated change. The first interval ends immediately before the second change. The second runs through December 2026. For the financial checks, compare versions that differ by just one change through the end of observation. For the first change this means comparing the first-change-only version with the unchanged version. The household bills include rent or owner charges plus three other utilities per month.

## Design a different cohort

Copy [config/longitudinal.yaml](config/longitudinal.yaml) and edit the file. The number of entries under `profiles` determines how many people are generated. Each entry supplies the country, template, seed, housing tenure and assumed commuting time in minutes. The shared observation period includes both endpoints. The generator samples other profile details and creates the records. The input seed and the persona-specific seed derived by SynthPKG are different. Keep the order and seeds fixed for within-person comparisons.

* Use `age_range` and `job_title` to constrain an initial profile. If either `hobbies` or `clubs` is present, the supplied lists replace the leisure draw for that person. Omitted lists then default to empty.
* Use `changes` to specify dated moves, job changes, entry into employment or retirement. Omit the list for an unchanged history. Dates must increase strictly and occur after the start. Use complete months and changes at month boundaries to reproduce the monthly comparison. A move sets the new home, tenure and journey time. Employment changes set an employer, title, mode and income tier. A student entering employment needs a new employed template.
* The `settings` mapping contains shared calendar, venue and communication assumptions. The ordinary generator supplies the remaining defaults from `privpkg/config/generation.yaml` and its locale files. Dated generation requires a common start date, city-level locations and venue-aware scheduling. Remove or adapt the optional `illustration` if changing the number of people or time window.
* To add dated enrolments, treatment or car ownership, copy the `periods` list in [optional-periods.yaml](config/optional-periods.yaml) into a profile. Its field names and values are examples. Period dates are inclusive. Courses and treatment generate date-only tutorials or appointments and invitations from the provider. The generator uses the first available weekday in each interval, skipping public holidays, trips and other optional occurrences. These dates do not reserve a slot in the ordinary hourly schedule. Measurements remain independent. Car ownership affects existing commutes only when `use_for_commute` is true. These optional periods do not enter the six reported histories or change the definition of a life phase.
* The dated study creates separate histories. The general multi-person generator has its own [social settings](../../privpkg/config/social_graph.yaml). Its counts and probabilities apply only after a pair qualifies. An attendee link alone does not establish a record in the second person's calendar. The separate [linked scenario](../../privpkg/timeline/demo.json) specifies both participants for CQ2, which checks the relationship and shared event in both calendars.

Validate the configuration before running it. The check constructs the profiles and checks the dated inputs without writing histories. Use a fresh output directory for each configuration. The runner archives the input YAML alongside the generated files.

```sh
python experiments/make/longitudinal_run.py --config my-cohort.yaml --check-config
python experiments/make/longitudinal_run.py runs/my-cohort --config my-cohort.yaml
python experiments/make/longitudinal_audit.py runs/my-cohort
python experiments/make/longitudinal_summary.py runs/my-cohort > runs/my-cohort/summary.json
```

The audit checks agreement with specified facts, chronological consistency and preservation of unaffected records. Neither a configured duration nor a deliberately specified link is an independent measure of realism. Use independent ratings or data withheld from calibration for that assessment.

## What changes

The inputs specify the profile type, country, initial tenure and journey duration, dated changes and their attributes. The rule-based generator selects individual activities, times, participants, visits, messages and transactions. The longitudinal extension runs the regular domain modules over the same continuous window for each set of circumstances. It keeps records for the dates when those circumstances apply. Linked messages retain the identity of the event they describe, even across a change. The graph records the periods of employment, study, retirement and residence, as applicable. A new combination of these periods starts a life phase.

The same individual and personal contacts persist. Changing jobs replaces the professional team. Moving changes housing, local destinations and travel times. Income follows employment, study or retirement. Rent and service charges follow the dwelling. Venue-aware scheduling tests whether a journey fits between existing commitments. After a short outing, the route can include a return home if both journeys fit and leave at least two hours at home. Trips, health history and wearable observations are held fixed across matched versions. Some domains, such as education, family care and club membership, only appear where applicable.

## How to read each directory in the six-person experiment

* `history.nq` contains both changes. Its four named graphs hold observed records, private facts, annotations and background knowledge. Annotations include provenance and text mentions. This experiment omits the generator's undated stock QA items.
* `unchanged.nq` keeps the starting circumstances throughout. `first_only.nq` includes only the first change. These controls reuse the same underlying plans and seed. They are paired comparisons for the same six people.
* `design.json` contains the dates, profile, circumstances, seeds, graph sizes and SHA-256 digests. `validation.json` reports SHACL on the reloaded observed graph of the two-change history using the base, venue and timeline shapes without inference.
* `audit.json` contains checks and measurements for each version, separated into the same three date ranges. For change one compare `unchanged.windows[1]` with `history.windows[1]`. For change two compare `first_only.windows[2]` with `history.windows[2]`. Window ends are exclusive. Income and housing figures are medians per payment or bill, including applicable special payments.

## What the checks establish

The audit reloads the files, verifies their digests and checks links, period dates, scheduled appointments, visits, commute destinations, payers, housing, and selected meeting follow-ups. For earlier dated records it compares subject identifiers and all their outgoing triples for the record classes in `TYPES`. It also checks that a move leaves payment dates, amounts and payers intact, and that employment changes preserve the housing and utility bills. The two comparisons may examine some of the same earlier records. A commute is derived from a recorded arrival, so exclude it from counts of independent calendar activities.

The dates, job attributes, income tiers, city-level travel times and assumed July–August school break are scenario inputs. The run exercises the rules and their cross-domain consequences. It does not estimate how often people make these changes, determine whether every routine is realistic or test LLM refinement. Human review would be needed for perceived plausibility. The simulator retains recurring templates and does not model continuous geolocation or ageing in detail.
