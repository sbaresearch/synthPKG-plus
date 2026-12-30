"""Last export check. System identifiers cannot stand in for people's names in email."""

import re

from paired_long.base import ID, ROOT, read, save


def guard(rows, view, env):
    events = {x["id"]: x for x in view["events"]}
    reasons = []

    def terms(text):
        return set(re.findall(r"\b[cemg]\d+\b", text))

    for m in view["mail"]:
        row = rows[m["id"]]
        x = events[m["meeting"]]
        known = set(env["contexts"][x["phase"]]["registry"])

        def blocked(candidate, previous):
            codes = terms(candidate) - terms(previous)
            if codes & known or any(k[0] in ("m", "g", "e") for k in codes):
                return "internal identifier in prose"
            return ""

        reason = blocked(row["before"], m["body"])
        if reason:
            reasons.append(
                dict(id=m["id"], stage="writer", reason=reason, proposed=row["before"])
            )
            row.update(before=m["body"], after=m["body"], writer_accepted=False)
        if row["before"] == row["after"]:
            continue
        reason = blocked(row["after"], row["before"])
        if reason:
            reasons.append(
                dict(id=m["id"], stage="revision", reason=reason, proposed=row["after"])
            )
            row.update(after=row["before"], export_rejected=reason)
    return reasons


def screen(folder):
    env = read(ROOT / "environment.json")
    v = read(folder / "view.json")
    raw = folder / "message-review-raw.json"
    target = folder / "message-review.json"
    rows = read(target)
    if not raw.exists() or not any("export_rejected" in x for x in rows.values()):
        save(raw, rows)
    rows = read(raw)
    reasons = guard(rows, v, env)
    save(folder / "message-export-checks.json", reasons)
    save(target, rows)
    return reasons


if __name__ == "__main__":
    import sys

    for arm in sys.argv[1:]:
        f = ROOT / arm / ID
        print(arm, screen(f))
