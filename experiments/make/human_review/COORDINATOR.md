# Coordinator guide (v14)

This is the coordinator guide of the protocol used in the paper (30 items per evaluator, about 30 minutes, two evaluators who completed it). It is reproduced from the coordinator archive (the word "researcher" is replaced by "evaluator"; the procedure is unchanged). The files it mentions that are not in this directory (`key.json`, the reviewer HTML forms and the reviewer archives) are withheld; see README.md.

```text
PERSONAL HISTORIES   /   COORDINATOR ONLY   /   v14

1   Send the forms

Send Reviewer-A-30min-v14.zip to one evaluator and Reviewer-B-30min-v14.zip to
the other. Each should unzip their own archive, read START-HERE.pdf and
open the HTML file on a computer. Keep this coordinator archive private.
Use reviewers who have not seen the key or completed the earlier forms.

2   Allow 30 minutes per person

Both reviewers work independently. Allow roughly 8 minutes for routines,
9 for questions and 7 for comparisons. The other 6 minutes cover reading,
changes in pace and returning one file. These times are estimates.
The forms work offline and store progress in the browser. Reviewers use
a timer. With two minutes left they should stop rating and download the
completed items. Accept a PARTIAL response if time runs out. Do not ask
anyone to guess. Nothing is submitted automatically.

3   Score the returns

Extract this archive. Put one downloaded JSON file from each evaluator in
the same folder as score.py and key.json. Use Python 3.9 or later in that
folder. If someone returned a PARTIAL file, substitute its actual name.

python3 score.py A-histories-v14-FINAL.json B-histories-v14-FINAL.json

Use only v14 responses. The scorer works offline with no extra packages.
It creates or replaces three files in review-results.

  overview.txt    Completion, scores, preference counts and agreement
  responses.csv   Individual responses matched to the hidden conditions
  summary.json    Breakdowns by method, person, decision type and reviewer

Keep the original files. Optional notes are only in the originals. Check
them privately for explanations of unclear items. Absent count categories
denote zero. An agreement of 0/0 means there were no assessable responses.

4   Interpret the ratings

Record the reviewers' roles, including authorship, and completion counts.
Report exact agreement and the number of omissions. Keep insufficient
evidence separate from ties. A response of “Cannot tell” may be correct
on a competency question. The comparisons ask for judgments and have no
prescribed answer.

Report answers for up to 12 questions per reviewer. Report evidence
selection and joint correctness for up to 9. CQ1, CQ6 and CQ9 require
only an answer.

The six people contribute two histories each. The twelve genuine revisions
include three messages and nine other decisions. Treat the results as
descriptive evidence about these examples. The sample is too small for
general claims about any particular type of revision.

Protocol.txt explains selection, counterbalancing and scoring. key.json
contains the answers, order of alternatives, source identifiers and model
judgments. frozen-manifest.json identifies the datasets and input files.
Checksums.txt identifies the two reviewer archives. Manuscript-update.tex
contains suggested wording for the paper and supplement.
```
