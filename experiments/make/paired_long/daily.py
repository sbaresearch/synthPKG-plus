"""Measure job and move differences on the same calendar days in each branch."""

from collections import defaultdict

from rdflib import Dataset

from longitudinal_summary import summary
from paired_long.base import ID, NG, ROOT, P, S, read, save


def daily(path):
    ds = Dataset()
    # Select just the agenda and place descriptions from the canonical N-Quads.
    # RDFLib parses the retained literals and links as usual.
    with path.open("rb") as src:
        lines = src.readlines()
    targets = {f"<{P.meetingMode}>".encode(), f"<{P.visitPurpose}>".encode()}
    selected = {t.split(b" ", 1)[0] for t in lines if t.split(b" ", 2)[1] in targets}
    fields = {
        f"<{p}>".encode()
        for p in (
            P.meetingPlatform,
            P.eventCategory,
            S.startDate,
            S.endDate,
            P.visitedPlace,
            S.location,
        )
    } | targets
    name = f"<{S.name}>".encode()
    keep = []
    for t in lines:
        n, p, _ = t.split(b" ", 2)
        if p == name or (n in selected and p in fields):
            keep.append(t)
    ds.parse(data=b"".join(keep).decode("utf-8"), format="nquads")
    g = ds.graph(NG["observed_pkg"])
    rows = defaultdict(list)
    for n, start in g.subject_objects(S.startDate):
        when = str(start)
        if "T" not in when:
            continue
        reason = str(g.value(n, P.visitPurpose))
        mode = str(g.value(n, P.meetingMode) or "")
        if reason in ("commute_depart", "commute_arrive"):
            place = g.value(n, P.visitedPlace)
            label = reason
            kind = "commute"
        elif mode:
            place = g.value(n, S.location)
            label = str(g.value(n, S.name))
            kind = str(g.value(n, P.eventCategory))
        else:
            continue
        rows[when[:10]].append(
            dict(
                at=when[11:16],
                end=str(g.value(n, S.endDate) or "")[11:16],
                name=label,
                category=kind,
                mode=mode,
                site=str(g.value(place, S.name))
                if place
                else str(g.value(n, P.meetingPlatform) or ""),
            )
        )
    return {d: sorted(rows[d], key=lambda t: t["at"]) for d in sorted(rows)}


def evaluate(arm):
    folder = ROOT / arm / ID
    audit = read(folder / "audit.json")
    from longitudinal_design import variants
    names = [name for _,name in variants(len(read(folder/"design.json")["changes"]))]
    details = {}
    for name in names:
        details[name] = daily(folder / (name + ".nq"))
    save(folder / "days.json", details)
    comparisons = []
    for i, (_, kind, _) in enumerate(read(folder / "design.json")["changes"], 1):
        res = dict(transition=kind)
        w = audit[names[i]]["windows"][i]
        start, end = w["start"], w["stop_exclusive"]
        res.update(start=start, stop_exclusive=end)
        branches = []
        for name in names[i - 1 : i + 1]:
            window = audit[name]["windows"][i]
            rows = {day: r for day, r in details[name].items() if start <= day < end}
            commute = {
                day
                for day, events in rows.items()
                if any(x["name"] == "commute_arrive" for x in events)
            }
            office = {
                day
                for day, events in rows.items()
                if any(
                    x["category"] == "work" and x["mode"] == "in_person" for x in events
                )
            }
            assert len(commute) == window["commute_days"]
            branches.append((rows, commute, office))
            res[name] = dict(
                window,
                office_days_with_onsite_meeting=len(commute & office),
                office_days_without_onsite_meeting=len(commute - office),
                onsite_days_without_commute=len(office - commute),
            )
        (pre, pdays, _), (post, ndays, _) = branches
        extra = sorted(ndays - pdays)
        with_school = [
            d
            for d in extra
            if all(
                any(x["name"] == "School Drop-off" for x in r.get(d, []))
                for r in [pre, post]
            )
        ]
        res.update(
            added_days=len(extra),
            removed_days=len(pdays - ndays),
            added_days_with_school=with_school,
        )
        comparisons.append(res)
        print(
            arm,
            kind,
            len(extra),
            len(pdays - ndays),
            len(with_school),
            with_school[:2],
            flush=True,
        )
    save(folder / "day-comparison.json", comparisons)
    save(ROOT / arm / "summary.json", summary(ROOT / arm))


if __name__ == "__main__":
    import sys

    for arm in sys.argv[1:]:
        evaluate(arm)
