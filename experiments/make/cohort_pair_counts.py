"""Count distinct colleague pairs separately from consecutive or recurring job overlaps."""
from itertools import combinations
import json
from pathlib import Path
import sys
from privpkg.generator.social_temporal import overlaps


def breakdown(root):
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    people = [read(f) for f in sorted(root.glob("long*/plan.json"))]
    plan = read(root / "link-plan.json")

    def pair(a, b):
        return tuple(sorted((a, b)))

    eligible = {
        (pair(a["uri"], b["uri"]), employer, start.isoformat(), end.isoformat())
        for a, b in combinations(people, 2)
        if a["locale"] == b["locale"]
        for employer, start, end in overlaps(a, b)
    }

    def interval(row):
        return (pair(row.get("host") or row["sender"], row.get("guest") or row["recipient"]),
                row["employer"], row["first"], row["last"])

    selected = {interval(row) for row in plan["contacts"]}
    meetings = {interval(row) for row in plan["events"]}
    messages = {interval(row) for row in plan["interactions"]}
    if not (meetings | messages) <= selected <= eligible:
        raise ValueError("Interaction or colleague relationship outside the eligible intervals")
    pairs, contacts, met, spoke = ({x[0] for x in rows}
                                  for rows in (eligible, selected, meetings, messages))
    return dict(eligible_pairs=len(pairs), eligible_intervals=len(eligible),
                selected_pairs=len(contacts), selected_intervals=len(selected),
                pairs_with_meetings=len(met), pairs_with_communications_only=len(spoke - met),
                pairs_without_interactions=len(contacts - met - spoke))


if __name__ == "__main__":
    print(json.dumps(breakdown(Path(sys.argv[1])), indent=2, sort_keys=True))
