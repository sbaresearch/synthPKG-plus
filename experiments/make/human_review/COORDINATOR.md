# Two-session human review · v7

The human assessment was carried out with two researchers (30 items each), and the paper reports the results. This folder contains the materials for running it. The answer key (reference answers that identify the planners, message versions and activity alternatives) and the individual responses are withheld and are not part of this repository, so the reported numbers cannot be recomputed from public files. If you also rate the material, open only your own reviewer archive until both independent submissions are complete.

## Distribution

1. Give one researcher Reviewer-A.zip and the other Reviewer-B.zip. Each receives only their own archive. Do not send the paper, supplement, model judgments, other packet or this folder. Both work independently.
2. Allow about two hours in two sittings. This is a planning estimate. Ask both researchers to record actual time and any interruptions or unclear instructions. The form has no time limit. Some job titles and transaction descriptions use German or French. Reviewers can mark insufficient evidence.
3. At the break, the researcher saves a JSON backup. Collect only A-review-v7-FINAL.json and B-review-v7-FINAL.json after both sessions. Retain the original responses before discussing disagreements. A partial file, test data or an older review cannot substitute for either final return.

## Workload per person

| Session | Task | Minutes |
|---|---|---:|
| 1 | Six three-year histories, each with three windows and one overall rating | 45 |
| 1 | Twelve three-day calendar excerpts | 12 |
| 1 | Instructions and saving | 3 |
| 2 | Twelve everyday excerpts from six matched pairs | 12 |
| 2 | Twelve questions on PKG-100 excerpts | 20 |
| 2 | Thirteen changed messages and five identical pairs | 13 |
| 2 | Thirteen activity comparisons and two identical pairs | 12 |
| 2 | Checking and export | 3 |

Both researchers assess the same 75 cases independently, with 18 in session 1 and 57 in session 2. They see the twelve questions in different orders. Each question uses a different example from PKG-100. The excerpts show 2–5 records each, with 40 displayed records in total. The supplementary four-person ontology test is separate.

## Scoring

Place both final files in a private folder with score.py and key.json. Use Python 3.10 or later. No additional libraries or online services are needed.

```sh
python3 score.py A-review-v7-FINAL.json B-review-v7-FINAL.json
```

The script writes two-session-assessment.json and refuses to replace an existing report. Use --output and a new filename to repeat scoring. Keep the report and the original notes private.

## Reporting

- **Ratings** include the two distributions, jointly assessable cases, insufficient evidence and ordinal Krippendorff’s alpha when defined. Null denotes undefined agreement. The by_history values are ordered A then B. Keep each person's two transition windows, stable window and overall judgment together. Describe changes and stable periods separately. The six rule-generated histories do not compare planners over three years.
- **Everyday routines** retain the six S/P pairs on the same dates. The selected windows describe active periods. The automated comparison still uses all 12 confirmation pairs. Report external calendar ratings by history. For each of the three matched pairs of sources, two excerpts describe the same person within each source.
- **Competency questions** cover one deliberately selected example per question. For each researcher, report the counts out of twelve that match the reference answer, the exact set of supporting records and both together. Also report how often the two researchers agree on each of these judgments. Inspect disagreements against the displayed evidence and the source identifiers in key.json. Keep initial scores intact. Q10 and Q11 deliberately lack evidence of actual vehicle use or payment. Their reference answers allow for insufficient evidence. These twelve cases test what readers can infer from short excerpts. They do not measure accuracy across the cohort or validate every query result.
- **Messages** decodes the text order before counting preferences, contradictions and omissions. Report accuracy and usefulness separately. Keep the five identical controls separate. A and B on identical pairs indicate sides only. Each of the 13 edited histories contributes one random edit. These results concern a typical edited history, with equal weight per history. The model-based audit covers all 27 edits and has a different denominator. The 11 histories without edits remain in the automated comparison.
- **Activities** asks which of two versions fits the same profile and calendar better. Decode A and B only after both returns. Report the two researchers’ counts for the 13 changed comparisons separately, preserving ties and insufficient evidence. Report agreement and two identical controls separately. Five edits were shared by the models. Count each displayed comparison once. The sample covers all eight histories changed by mini and all ten changed by Astra, with twelve distinct source histories. One history contributes two different comparisons. Do not treat these as independent observations or infer a model ranking. To compare with Claude, use the matching activity identifiers and model in edits.csv, never the whole-quarter judgment. Do not show the source files or model judgments before collection.
- **Limits** include no independent meeting–message reference links or manual estimates of behavioural flag precision. The external query measures the availability of explicit dates. The review covers the standard procedure on the confirmation cohort. The separate evidence conditions receive automated assessment only.
- **Audit trail** links person codes and record IDs to the original graph through longitudinal-record-map.json. Original returns contain the review notes. Save both initial judgments and any subsequent decisions separately.

Before submission, document the researchers’ relevant experience, familiarity with the generator, any developer involvement, review time and protocol deviations. Check applicable institutional requirements. Replace pending statements only after scoring both genuine returns.
