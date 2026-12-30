"""Replay the writer and final veto separately. Do not synthesise IDs for old P meetings."""

import argparse
from collections import Counter
from pathlib import Path

import confirmation
from confirmation_diagnostics import index, range_matches, require
from journal import (
    behaviour,
    draft,
    experiment,
    measure,
    planning,
    repair,
    writer_audit,
)
from journal.common import read, save, table
from journal_v5 import clock_status, prepare, title_ok


def replay(base, dest):
    histories = []
    changes = []
    blocked = []
    for h in sorted((base / "confirmation").glob("*_[SP]_01")):
        p = read(h / "profile.json")
        raw = read(h / "schedule.json")
        d, _ = experiment.project(raw)
        w = read(h / "writer.json")
        old, log = writer_audit.protect(p, d, w)
        require(
            old == read(h / "initial/records.json")
            and log == read(h / "writer-log.json"),
            "Frozen inputs changed",
        )
        new, newlog = writer_audit.protect(p, d, w, replay_text_checks=True)
        a, b, source = index(old), index(new), index(w)
        count = Counter()
        for k, r in source.items():
            if r["kind"] == "message":
                count["messages"] += 1
                e = source[r["about"]]
                if range_matches(r["text"], e):
                    count["correct_ranges"] += 1
                    count["before_preserved"] += int(range_matches(a[k]["text"], e))
                    count["after_preserved"] += int(range_matches(b[k]["text"], e))
                if "ambiguous timestamp" in index(log).get(k, {}).get(
                    "reasons", []
                ) and not range_matches(r["text"], e):
                    count["other_ambiguous"] += 1
                    count["other_unchanged"] += int(a[k]["text"] == b[k]["text"])
                for version, rec in (("before", a[k]), ("after", b[k])):
                    status = clock_status(rec["text"], e)
                    count[version + "_clock_" + status] += 1
                    day = behaviour.stated_day(rec["text"], e["start"][:4])
                    count[version + "_day_match"] += int(day == e["start"][:10])
                    count[version + "_day_flag"] += int(
                        bool(day) and day != e["start"][:10]
                    )
            if r["kind"] == "meeting":
                count["before_bad_title"] += int(not title_ok(a[k]["text"]))
                count["after_bad_title"] += int(not title_ok(b[k]["text"]))
            if a[k] != b[k]:
                changes.append(
                    dict(
                        history=h.name,
                        id=k,
                        kind=r["kind"],
                        writer=r["text"],
                        before=a[k]["text"],
                        after=b[k]["text"],
                        reasons=" | ".join(index(newlog).get(k, {}).get("reasons", [])),
                    )
                )
        # This second counterfactual holds the entire original draft and model candidates fixed.
        # It is separate from changing the inputs to the critic.
        topics = {r["id"]: r["text"] for r in d if r["kind"] == "meeting"}
        candidate = read(h / "model/records.json")
        orig = read(h / "structural/records.json")
        published = read(h / "revised/records.json")
        require(orig == old, "Expected identical initial/structural graphs")
        novel, audit = repair.guard_messages(
            dict(p, journal_version=5),
            orig,
            candidate,
            written_dates=True,
            protected_topics=topics,
        )
        old_id = index(published)
        for k, r in index(novel).items():
            if r == old_id[k]:
                continue
            blocked.append(
                dict(
                    history=h.name,
                    id=k,
                    previous=old_id[k]["text"],
                    now=r["text"],
                    reasons=" | ".join(index(audit)[k]["reasons"]),
                )
            )
        count["accepted_before"] = sum(x != a[k] for k, x in old_id.items())
        count["accepted_after"] = sum(x != a[k] for k, x in index(novel).items())
        histories.append(dict(history=h.name, **dict(count)))
    require(len(histories) == 24, "Expected 24 matched histories")
    keys = sorted(set().union(*(set(x) - {"history"} for x in histories)))
    counts = {k: sum(r.get(k, 0) for r in histories) for k in keys}
    table(
        dest / "writer-changes.csv",
        changes,
        ["history", "id", "kind", "writer", "before", "after", "reasons"],
    )
    table(
        dest / "veto-changes.csv",
        blocked,
        ["history", "id", "previous", "now", "reasons"],
    )
    table(dest / "by-history.csv", histories, ["history"] + keys)
    # Regenerate S at the same seeds. No titles are used to infer membership.
    series = []
    identity_review = []
    cohort, _ = confirmation.roster()
    for name, (person, plan, seed) in cohort.items():
        person, plan = prepare(person, plan)
        raw = planning.rule_records(person, plan, seed, coordinated=True)
        history = base / "confirmation" / (name + "_S_01")
        previous = index(read(history / "proposals.json"))
        published = read(history / "initial/scores.json")["ledger"]
        native = index(raw)
        require(
            {k for k in native if native[k]["kind"] == "meeting"}
            == {k for k in previous if previous[k]["kind"] == "meeting"},
            "Different meeting IDs",
        )
        for key, status in published.items():
            if not key.startswith("weekly_slot|"):
                continue
            k = key.split("|")[1]
            row = native[k]
            require(
                all(
                    row[f] == previous[k][f] for f in ("start", "end", "text", "place")
                ),
                "Not the same meeting",
            )
            identity_review.append(
                dict(
                    profile=name,
                    id=k,
                    scheduled_title=row["text"],
                    scheduled_start=row["start"],
                    title_result=status,
                    source_series=row.get("series_id", ""),
                    contact_changed=row.get("contact") != previous[k].get("contact"),
                )
            )
        schedule, _ = draft.reconcile(plan, raw)
        rows, _ = experiment.project(schedule)
        altered = [
            dict(x, text="Other subject")
            if x["kind"] == "meeting" and x["id"] != "review"
            else x
            for x in rows
        ]

        def weekly(items):
            res = behaviour.assess(items, plan, schedule)
            return {
                k: v for k, v in res["ledger"].items() if k.startswith("weekly_slot|")
            }

        before, after = weekly(rows), weekly(altered)
        require(before == after, f"Renaming changed slots in {name}")
        g = measure.graph(plan, rows).graph(measure.OBS)
        links = list(g.subject_objects(measure.S.superEvent))
        require(
            len(links) == sum("series_id" in x for x in rows),
            f"Lost RDF series links in {name}",
        )
        series.append(
            dict(
                profile=name,
                series_links=len(links),
                weekly=len(before),
                changed_by_renaming=len(before.items() ^ after.items()),
            )
        )
    table(dest / "series.csv", series)
    table(dest / "weekly-membership.csv", identity_review)
    counts["legacy_weekly"] = len(identity_review)
    counts["legacy_flags_without_series"] = sum(
        x["title_result"] == "flag" and not x["source_series"] for x in identity_review
    )
    counts.update(
        {
            k: sum(r[k] for r in series)
            for k in ("series_links", "weekly", "changed_by_renaming")
        }
    )
    save(dest / "summary.json", counts)
    print(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    replay(args.base, args.dest)
