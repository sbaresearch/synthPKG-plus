"""Compare a fresh run against the reference, ignoring wall and CPU time."""
import argparse
import json
from pathlib import Path
from cohort_generate import digest


def verify(actual, reference):
    load=lambda path:json.loads(path.read_text())
    # The experiment froze its individual histories before integrating the
    # social layer. Retain the original source manifest alongside the package
    # manifest and verify the full replay against the latter when present.
    expected_source = reference/"replay-source.json"
    if not expected_source.exists():
        expected_source = reference/"source.json"
    if digest(actual/"source.json") != digest(expected_source):
        raise ValueError("Generator source differs")
    for name in ("social-policy.yaml","view-checks.json"):
        if (reference/name).exists() != (actual/name).exists() or (
                (reference/name).exists() and digest(reference/name) != digest(actual/name)):
            raise ValueError(f"{name} differs")
    for name in ("cohort.yaml","longitudinal.yaml","draws.json",
                 "settings-source.yaml","social-settings.yaml","link-plan.json","shared-checks.json"):
        if digest(actual/name)!=digest(reference/name):
            raise ValueError(f"{name} differs")
    if (reference/"record_choices.yaml").exists():
        if digest(actual/"record_choices.yaml")!=digest(reference/"record_choices.yaml"):
            raise ValueError("Record catalogue differs")
    for path in reference.glob("long*/receipt.json"):
        folder=actual/path.parent.name
        if digest(folder/"history.nq")!=load(path)["sha256"]:
            raise ValueError(f"History differs for {folder.name}")
        for name in ("coverage.json","plan.json","responses.json"):
            if digest(folder/name)!=digest(path.parent/name):
                raise ValueError(f"{folder.name}/{name} differs")
        if (path.parent/"preference-audit.json").exists():
            if digest(folder/"preference-audit.json")!=digest(path.parent/"preference-audit.json"):
                raise ValueError(f"{folder.name} preference evidence differs")
        for key in ("violations","conforms","messages"):
            if load(folder/"validation.json")[key]!=load(path.parent/"validation.json")[key]:
                raise ValueError(f"Validation differs for {folder.name}")
    if digest(actual/"links.nq")!=load(reference/"link-run.json")["sha256"]:
        raise ValueError("Shared event data differ")
    if load(actual/"merge-run.json")["sha256"]!=load(reference/"merge-run.json")["sha256"]:
        raise ValueError("Merged uncompressed dataset differs")
    print("Verified inputs, plans, all histories, shared events, coverage, SHACL summaries and merged graph digest.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actual",type=Path)
    parser.add_argument("reference",type=Path)
    args=parser.parse_args()
    verify(args.actual,args.reference)
