"""Supplementary capacity check only, using the old March failure. No holdout data."""

import argparse
from pathlib import Path

from confirmation import verify
from journal import planning, safeguards, setting
from journal.common import read, save
from journal.mini import Api, Budget


def prepare(source, dest):
    old = read(source / "proposals.json")
    meetings = [
        r for r in old if r["kind"] == "meeting" and r["start"][:7] == "2026-03"
    ]
    earlier = [
        r for r in old if r["kind"] in ("trip", "health") or r["start"][:7] < "2026-03"
    ]
    earlier = [r for r in earlier if r.get("about") not in {x["id"] for x in meetings}]
    data = dict(plan=read(source / "profile.json"), meetings=meetings, earlier=earlier)
    for k in ("goals", "outline"):
        data[k] = read(next((source / "responses" / k).glob("*.json")))["response"]
    save(dest / "stress-input.json", data)


def run(base, live=False, source=None):
    verify(base)
    out = base / "stress" / "march_01"
    if source is not None:
        prepare(source, out)
    x = read(out / "stress-input.json")
    p = x["plan"]
    m = x["meetings"]
    assert len(m) == 26 and all(r.get("contact") and r["place"] != "online" for r in m)
    month = "2026-03"
    rows = x["earlier"] + m
    planning.validate(rows, p)
    api = Api(out, Budget(base, max_attempts=3500) if live else None)
    for kind in ("message", "visit"):
        d = dict(
            plan={k: v for k, v in p.items() if k != "targets"},
            earlier=m,
            month=month,
            kind=kind,
            goals=x["goals"],
            outline=x["outline"],
        )
        prompt = setting.prompt(kind, month, planning.instruction(kind, month))
        if kind == "message":
            d["shared"] = {r["id"]: r["contact"] for r in m}
            prompt += " Only invite to meetings listed in shared. Each value is the participant and sender for that meeting. A personal work block has no invitation. Send reminders only after the invitation."
            prompt = prompt.replace(
                " Include an invitation for review during January.", ""
            )
            prompt += " The month 2026-03 refers to the meeting, not the sending date. Send invitations before the meeting, including in an earlier month if appropriate, but never before 2026-01-01. Only use that meeting's participant. Return an empty array if none."
        else:
            d["sites"] = [r["id"] for r in m]
            prompt += " Use the ids in sites exactly once each. This request is for 2026-03 only. No earlier records. If no such records are needed use an empty array."
        r = safeguards.linked_batches(rows, p, month, d, prompt, api)
        print(
            kind,
            len(m),
            len(r["unresolved"]),
            [len(b["requested"]) for b in r["attempts"]],
        )
    match = {r["id"]: r for r in m}
    result = {}
    for kind, fields in (
        ("message", ("contact",)),
        ("visit", ("place", "start", "end")),
    ):
        good = set()
        for r in rows:
            if r["kind"] != kind or r.get("about") not in match:
                continue
            t = match[r["about"]]
            if all(t[k] == r[k] for k in fields) and (
                kind != "message" or r["start"] < t["start"]
            ):
                good.add(t["id"])
        result[kind] = len(good)
    print(result)
    save(out / "matches.json", result)
    save(out / "output.json", [r for r in rows if r.get("about") in match])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--live", action="store_true")
    a = p.parse_args()
    run(a.base, a.live, a.source)
