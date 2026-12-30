"""Only reuse responses keyed by the exact earlier prompt, never outcomes from other scenarios."""

import shutil

from paired_long.base import ID, ROOT, read, save
from paired_long.expanded.prepare import sha


def run():
    src = ROOT.parents[1] / "pkg6-v3" / ID
    assert read(src / "environment.json") == read(ROOT / "environment.json")
    for f in ["history.nq", "unchanged.nq", "first_only.nq", "view.json"]:
        assert sha(src / "Rule" / ID / f) == sha(ROOT / "Rule" / ID / f), f
    cached = set()
    for step in [
        "correspondence",
        "critique_text",
        "edit_text",
        "verify_text",
        "review_patterns",
        "choose_patterns",
        "verify_patterns",
        "continuity",
        "verify_continuity",
        "blind_behaviour",
    ]:
        for f in (src / "calls" / step).glob("Rule*/requests/*.json"):
            r = src / "provider/responses" / f.name
            if r.exists():
                cached.add(f.stem)
                shutil.copyfile(r, ROOT / "provider/responses" / r.name)
    save(ROOT / "archived-keys.json", sorted(cached))
    print("Matched cases and inputs. Cached eligible responses", len(cached))


if __name__ == "__main__":
    run()
