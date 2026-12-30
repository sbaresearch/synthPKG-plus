"""Plan counterpart identities before invitations are generated."""

import re
from collections import defaultdict

from .common import save

PROMPT = """Choose a contact for each group of shared appointments. The keys are appointment ids. Values must be contact ids from the supplied choices. Repeated occurrences of the same series have a single choice. Select a role appropriate to the activity. A private block of work is solo. Return {"participants":{"id":"contact"}}. Never create a person."""


def choices(row, plan):
    text = row["text"].casefold()
    names = [
        k
        for k, (n, _) in plan["contacts"].items()
        if re.search(r"\b" + re.escape(n.casefold()) + r"\b", text)
    ]
    if names:
        return names
    if re.search(
        r"\b(solo|personal time|focus time|independent study|prepare|preparation|write|writing|drafting|read|reading)\b",
        text,
    ) and not re.search(r"\b(with|meeting|call|discussion|group|team)\b", text):
        return ["solo"]
    roles = ("team member", "manager")
    if re.search(r"\b(friend|friends|social|leisure|family|hobby)\b", text):
        roles = ("friend", "relative")
    elif re.search(r"\b(client|customer)\b", text):
        roles = ("client contact", "manager")
    eligible = [k for k, (_, role) in plan["contacts"].items() if role in roles]
    if not eligible:
        raise ValueError("No compatible contact in the profile")
    return eligible


def spec(data):
    fields = {k: {"enum": v["choices"]} for k, v in data["activities"].items()}

    def obj(d):
        return dict(
            type="object", required=list(d), properties=d, additionalProperties=False
        )

    return obj({"participants": obj(fields)})


def assign(rows, plan, earlier=(), call=None, scope="all"):
    """Keep supplied identities. A fixed appointment is never rewritten."""
    groups = defaultdict(list)
    fixed = {r["id"] for r in plan["commitments"]}

    def group(r):
        if plan.get("journal_version") == 5:
            return (
                ("series", r["series_id"]) if r.get("series_id") else ("event", r["id"])
            )
        title = " ".join(r["text"].lower().split())
        recurring = any(
            s["title"].casefold() in title for s in plan.get("series", [])
        ) or re.search(r"\b(weekly|monthly|daily)\b", title)
        return ("series", title) if recurring else ("event", r["id"])

    anchors = defaultdict(set)
    for r in [*earlier, *rows]:
        if r["kind"] != "meeting":
            continue
        if r.get("contact"):
            anchors[group(r)].add(r["contact"])
    for r in rows:
        if r["kind"] == "meeting" and not r.get("contact") and r["id"] not in fixed:
            groups[group(r)].append(r)
    slots = {}
    for key, items in groups.items():
        first = items[0]
        allowed = choices(first, plan)
        known = anchors[key].intersection(allowed)
        if len(known) == 1:
            allowed = sorted(known)
        slots[first["id"]] = dict(
            activity=first["text"], occurrences=len(items), choices=allowed
        )
    if not slots:
        return []
    decision = {k: v["choices"][0] for k, v in slots.items()}
    if call is not None:
        reply = call(
            "participants-" + scope,
            PROMPT,
            dict(activities=slots, contacts=plan["contacts"], job=plan["job"]),
        )
        decision = reply.get("participants", {})
        if not isinstance(decision, dict) or set(decision) != set(slots):
            raise ValueError("Incomplete appointment assignments")
    log = []
    for items in groups.values():
        idx = items[0]["id"]
        c = decision[idx]
        if c not in slots[idx]["choices"]:
            raise ValueError("Unknown or incompatible contact")
        for r in items:
            if c != "solo":
                r["contact"] = c
            log.append(
                dict(
                    id=r["id"],
                    activity=r["text"],
                    contact=c,
                    options=slots[idx]["choices"],
                )
            )
    if hasattr(call, "root"):
        save(call.root / "participants" / (scope + ".json"), log)
    return log
