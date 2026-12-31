# Behavioural refinement on 24 existing personal histories

> Development material, not reported in the paper. Its models and S/P comparison differ from the PKG-6×4 study of the paper.

Both refiners started from the same 24 three-month histories after the structural and message stages. The 12 fictional individuals each have a rule-planned history (S) and an LLM-planned history (P) for January to March 2026. All profiles matched the archived confirmation inputs. The three people from the development pilot are excluded. The 24 histories describe 12 people, so meeting counts and paired versions are not independent samples.

The method was [frozen](freeze.json) after [105 passing tests](regression.log) and before any calls. The refiner may move a meeting within its authorised window, including a different day. It can reschedule a single identifiable occurrence of a recurring meeting when there is a clash, and retain an incidental purchase where it does not depend on the edit. A rejected selection can receive one alternative attempt with feedback. Both models used the same prompts, limits and safeguards. No changes were made to the method during or after the experiment.

## Existing histories

Claude Opus 5.6 compared the original and revised quarter without planner or refiner labels. A preference counts only when it holds in both presentation orders. Identical inputs share a cached response. The whole-quarter comparison is primary. A separate comparison of each edited group in the original context is descriptive. These are model judgments of relative plausibility. The study does not establish human agreement or population realism.

| Refiner | Planner | Histories | Changed | Revised preferred | Original preferred | Order dependent | Unchanged |
|---|---|---:|---:|---:|---:|---:|---:|
| GPT-5.4 mini | S | 12 | 5 | 4 | 0 | 1 | 7 |
| GPT-5.4 mini | P | 12 | 3 | 3 | 0 | 0 | 9 |
| GPT-6.3 Astra | S | 12 | 7 | 7 | 0 | 0 | 5 |
| GPT-6.3 Astra | P | 12 | 3 | 3 | 0 | 0 | 9 |

The original calendars contain 526 S and 263 P meetings. Mini changed the contact in 12 groups covering 23 meetings. Astra changed contacts in 13 groups covering 47 meetings and moved four other meetings. No venue changed. One series can account for many meetings. Claude preferred 10 of mini's 12 individual edits and all 17 of Astra's. One mini edit tied and one depended on order. In direct comparisons 17 pairs were identical. Claude preferred Astra in five, mini in one and gave different judgments by order in one.

The original 49 flags comprised 47 deviations from the time of a recurring activity inferred from its title, one insufficient transfer interval and one office visit outside opening hours. Astra moved the latter meeting and visit from 11 February, 19:50–21:50, to 12 February, 14:00–16:00. Both models left a 15-minute office-to-café gap where the configured minimum was 30 minutes. The 47 recurring-time flags are possible deviations, not proven contradictions. No new flags, lost checks, SHACL violations or lost reference evidence appeared in the 24 histories with either refiner. Both fixed questions remained answerable in every history.

[Per history and both orders](histories.csv) · [Changed activities and individual judgments](edits.csv) · [Direct comparison](head-to-head.csv) · [Original and final flags](flags.csv)

## Separate tests with known errors

The [calendar tests](test-calendars.csv) use small constructed calendars derived from the twelve profiles. One test per profile has a clash and one has a matched valid calendar. Each of three mechanisms occurs four times. Both models resolved all four trip conflicts requiring next-day moves and all four conflicts involving an incidental purchase. Astra resolved all four recurring-meeting clashes. Mini left one unchanged. Claude preferred every successfully repaired calendar in both orders. All twelve valid calendars remained unchanged under both models. A correctly moved recurring meeting deviates from its usual slot. The raw flag remains in the table, and the independent scoring rule allows the exception. These cases demonstrate capability on selected mechanisms rather than the prevalence of errors in generated data.

The [archived tests](upstream.csv) evaluate the upstream structural and message stages against the 12 known errors and 12 controls in validation-v4/fresh. Rules repaired six. Each model added five repairs under the frozen scorer, for 11 of 12. All 12 controls passed and their target records remained unchanged. The scorer missed a valid negation in Astra's online invitation (“coming to the laboratory in person is not required”). Mini replaced the instruction with “joining online is compulsory”, retaining a requirement that the meeting record does not establish. The automatic score has been retained. The archived tests use their reference labels. Claude evaluated the calendar experiments.

## Verification and cost

The [ledger](spending.json) records 110 GPT-5.4 mini, 120 GPT-6.3 Astra and 145 Claude Opus 5.6 requests. The estimated total at standard token rates was USD 5.130882, with no pending reservations, within the shared USD 15 ceiling. This excludes the cost of originally creating the archived inputs. It is an estimate based on usage returned by the providers. The manifest contains the rates and file hashes. The prices used were those for [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini), [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) and [Claude Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview).

From the repository root with the study dependencies installed, run `python experiments/make/results/behavioural-full/replay.py`. The offline verifier checks source hashes, reconstructs the model requests and reproduces all 148 outputs from 375 saved responses in [the evidence archive](evidence.json.gz). No API keys are needed. The archive includes input calendars, schedules, model responses, edit decisions, outcomes and separately stored test labels. All 148 outputs matched in the verification run.
