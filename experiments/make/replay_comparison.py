"""Reproduce the two matched comparisons and diagnostics from stored responses only."""

import argparse
import gzip
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "synthpkg"))
os.environ["SYNTHPKG_NO_DOTENV"] = "1"
os.environ["SYNTHPKG_ALLOW_NO_OSM"] = "1"
import matched_report
import life_changes
import message_audit
import title_sensitivity
import transfer
import transfer_controls
from journal import analysis
from journal.common import read, save, table

REF = HERE / "results" / "matched"


def outcome_checks(source, out):
    """Post hoc counts, reported separately from the original automated measures."""
    rows = []
    for case in sorted(source.glob("*_01")):
        for stage in ["structural", "revised"]:
            idx = {r["id"]: r for r in read(case / stage / "records.json")}
            for r in idx.values():
                if r["kind"] != "message" or r.get("about") not in idx:
                    continue
                event = idx[r["about"]]
                if event["kind"] != "meeting":
                    continue
                topic = event["text"].casefold()
                text = r["text"].casefold()
                if topic == "ward round" or (
                    event["place"] != "online" and "online" in text
                ):
                    rows.append(
                        dict(
                            history=case.name,
                            stage=stage,
                            id=r["id"],
                            event=event["id"],
                            title=topic,
                            place=event["place"],
                            ward_round=int("ward round" in text),
                            project_review=int("project review" in text),
                            online=int("online" in text),
                            message=r["text"],
                        )
                    )
    table(out / "topic-check.csv", rows)


def run(out):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    responses = json.loads(gzip.decompress((REF / "responses.json.gz").read_bytes()))
    for item, response in responses.items():
        dest = (out / item).resolve()
        if (
            not dest.is_relative_to(out)
            or "responses" not in dest.parts
            or dest.suffix != ".json"
            or dest.stem != response["key"]
        ):
            raise ValueError("Unsafe or invalid archive member")
        save(dest, response)
    for name in ["main", "replication"]:
        source = out / name
        transfer.run(
            source, replication=name == "replication", workers=1, notice_policy="legacy"
        )
        if read(source / "protocol.json") != read(REF / name / "protocol.json"):
            raise ValueError("Changed roster")
        matched_report.report(source, out / (name + "-scores"), verify=True)
        for f in source.glob("*_01/usage.jsonl"):
            used = set()
            for line in f.read_text().splitlines():
                rec = json.loads(line)
                used.add((rec["stage"], rec["key"]))
            stored = {
                (v.parent.name, v.stem) for v in f.parent.glob("responses/*/*.json")
            }
            if used != stored:
                raise ValueError("Response log mismatch " + str(f))
        message_audit.run(source, out / (name + "-audit"), None)
        outcome_checks(source, out / (name + "-scores"))
    life_changes.run(out / "timeline")
    analysis.review(out / "main")
    transfer_controls.run(out / "controls", None)
    title_sensitivity.run(out / "main", out / "title-rerun", None)
    count = 0
    for f in sorted(REF.rglob("*")):
        if f.suffix not in (".csv", ".json"):
            continue
        rel = f.relative_to(REF)
        if (out / rel).read_bytes() != f.read_bytes():
            raise ValueError("Reproduction mismatch " + str(rel))
        count += 1
    print(
        "Verified",
        count,
        "reference files and",
        len(responses),
        "saved responses. No API requests.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path, help="A new output directory")
    run(p.parse_args().out)
