# w3id publication of the SynthPKG+ ontology

| Identity | IRI |
|---|---|
| Ontology IRI | `https://w3id.org/synthpkg-plus/` |
| Version IRI | `https://w3id.org/synthpkg-plus/1.0` |
| Namespace of the SynthPKG v1.0 terms (prefix `synthpkg:`) | `https://w3id.org/synthpkg/` |
| Namespace the paper uses for the terms added in SynthPKG+ (prefix `plus:`) | `https://w3id.org/synthpkg-plus/` (registered; same IRI as the ontology document) |

In this release the v1.0 terms and the 36 added terms are all defined under `https://w3id.org/synthpkg/` (the ontology and
the generated data), so no term IRI has moved. The paper writes the added terms as `plus:` for `https://w3id.org/synthpkg-plus/`.

The 36 added terms (`plus:`) are 16 classes, 14 object properties, 5 datatype properties and 1 annotation property:

- Classes: `Activity`, `CareArrangement`, `ClubMembership`, `CompetencyQuestion`, `History`, `HobbyPeriod`, `InternalReview`,
  `Invitation`, `Ownership`, `Parenting`, `Payment`, `Period`, `RequiredTutorial`, `RetirementPeriod`, `Transition`, `TreatmentPeriod`.
- Object properties: `affectedPeriod`, `agent`, `arrivalVisit`, `asset`, `atHome`, `coCarer`, `dependent`, `duringStudy`,
  `owner`, `participant`, `period`, `sourcePeriod`, `underRole`, `usesVehicle`.
- Datatype properties: `kind`, `meetingPlatform`, `mode`, `roleWorkMode`, `workplace`.
- Annotation property: `lifeDomain`.

Published files (GitHub Pages, `https://sbaresearch.github.io/synthPKG-plus/w3id/`): `index.html` (pyLODE landing page),
`widoco/` (WIDOCO 1.4.26), `synthpkg-plus.ttl` (the ontology), plus the config, calibration and SHACL modules.
Regenerate with `python scripts/sync_w3id.py --docs --widoco` (the WIDOCO jar is downloaded to `tools/`, git-ignored;
sha256 `6cb1efc20c213206bb2bcf0591a8c73c16c64765acb8ad411225e619b5d77b66`).

## w3id status

1. `synthpkg-plus/.htaccess` (= `htaccess-synthpkg-plus.txt`): registered, perma-id PR #7708 merged. The root serves HTML or
   Turtle by content negotiation, `/1.0` the versioned Turtle, `/<Term>` an anchor in the landing page.
2. **Follow-up, not yet submitted:** change to the existing `synthpkg/.htaccess` (= `htaccess-synthpkg-proposed.txt`) so the
   root shows the same landing page and the 36 added terms resolve under `/synthpkg/<Term>` to their anchors. Until then the
   IRIs the data use for the added terms (for example `https://w3id.org/synthpkg/underRole`) land on the v1.0 page, which does not define them.
   Every rule in the proposal points to the SynthPKG+ Pages only; the existing per-term rules were not readable here, so merge by hand and keep them.
3. **Anchors:** `htaccess-synthpkg-plus.txt` mirrors the live file verbatim; its term rule sends `/<Term>` to `index.html#<Term>`.
   pyLODE derives ids from labels and numbers duplicates (synthpkg:kind would be `scenariocategory`, lifeDomain `lifedomain`,
   Activity `Activity1` while prov:Activity owns `Activity`), so `scripts/sync_w3id.py` renames them after generation: every synthpkg
   term gets `id="<Term>"` and a homonym from another vocabulary becomes `prov_Activity`, `schema.org_Trip`. No further w3id PR is needed for the term anchors.

Regenerate the rule files with `python scripts/gen_w3id_htaccess.py --v1 <SynthPKG v1.0 synthpkg.ttl>`.

**Kept version IRIs:** `owl:versionIRI` in `privpkg-config.ttl` (`.../config/1.0+make.dev`) and `calibration.ttl` (`.../calibration/1.0+make.dev`) are unchanged because the live w3id rules redirect those exact IRIs; renaming them would need another w3id PR. See `datasets/README.md`, "Known frozen leftovers".
