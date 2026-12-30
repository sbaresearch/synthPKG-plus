"""Build two review bundles after running the CQ and external link commands."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from journal.packets import packets

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(
            "Usage: python experiments/make/pack-review.py CQ_OUTPUT EXTERNAL_OUTPUT DESTINATION"
        )
    packets(*map(Path, sys.argv[1:]))
