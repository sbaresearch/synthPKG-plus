"""Summarise the current assessment. Recompute from the archive with --assess."""
from pathlib import Path
import sys, csv

if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("For the archived batch run, use the meter in the frozen archive. "
                 "To recalculate current costs, run bash experiments/make/run-study.sh --assess --out NEW_DIRECTORY.")
    with Path(__file__).with_name("run-cost.csv").open(encoding="utf-8-sig") as src:
        data = list(csv.DictReader(src))
    for group in ("generation", "refinement", "assessment", "primary", "sensitivity_only"):
        selected = [x for x in data if (x["group"] != "sensitivity_only" if group == "primary"
                                        else x["group"] == group)]
        print(group, sum(int(x["calls"]) for x in selected), "requests, USD",
              f"{sum(float(x['usd']) for x in selected):.2f}")
