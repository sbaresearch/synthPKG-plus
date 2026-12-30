from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "docs" / "viewer"


@pytest.fixture(scope="session")
def site():
    """The published v1.0-style static viewer (``python -m viewer.export --dataset data/PKG-6x4 --out docs/viewer``)."""
    if not (SITE / "data/index.json").is_file():
        pytest.skip("docs/viewer is not built")
    return SITE
