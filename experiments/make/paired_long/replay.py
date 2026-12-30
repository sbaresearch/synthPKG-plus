"""Exploratory test on frozen first-pilot inputs. Never writes to that pilot."""

from concurrent.futures import ThreadPoolExecutor

from paired_long.base import HERE, ID, ROOT, client, read, save
from paired_long.strong import critique


def run(live):
    old = HERE.parents[2] / "runs/french-parent"
    env = read(old / "environment.json")
    c = client(live)

    def one(arm):
        v = read(old / arm / ID / "view.json")
        _, data, result = critique(c, arm, env, v, "diagnostic_old_history")
        save(
            ROOT / ("diagnostic-old-" + arm + ".json"),
            dict(assessed=data, report=result),
        )
        print(arm, "old history concerns", len(result["concerns"]), flush=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(one, ["Rule", "LLM"]))


if __name__ == "__main__":
    import sys

    run("--live" in sys.argv)
