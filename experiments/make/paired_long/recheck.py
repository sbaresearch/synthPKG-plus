"""Recompute the recurrence statistic from the extracted RDF event rows."""

from paired_long.base import ID, ROOT, read, save
from paired_long.finish import digest
from paired_long.measure import cadence


def recheck():
    env = read(ROOT / "environment.json")
    for arm in ("Rule", "LLM"):
        p = ROOT / arm / ID
        summary = read(p / "snapshot-audit.json")
        if set(summary) != {"before", "after"}:
            raise ValueError("incomplete snapshot")
        for key, row in summary.items():
            assert row["sha256"] == digest(p / f"{key}.nq")
            events = read(p / ("events-" + key + ".json"))
            result = cadence(events, env)
            row["behavioural"]["recurrence"] = result
            print(
                arm,
                key,
                result["occurrences"],
                result["excess"],
                len(row["behavioural"]["overlaps"]),
            )
        save(p / "snapshot-audit.json", summary)


if __name__ == "__main__":
    recheck()
