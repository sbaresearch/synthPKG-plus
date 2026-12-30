"""PY given as a relative path must be made absolute by common.sh (scripts cd later)."""
import os
import subprocess
import sys
from pathlib import Path

COMMON = Path(__file__).resolve().parents[2] / "scripts" / "reproduce" / "common.sh"


def test_relative_py_becomes_absolute(tmp_path):
    (tmp_path / "bin").mkdir()
    link = tmp_path / "bin" / "python"
    link.symlink_to(sys.executable)
    out = subprocess.run(
        ["bash", "-c", f'source "{COMMON}"; cd /; printf %s "$PY"'],
        cwd=tmp_path, env={**os.environ, "PY": "bin/python"},
        capture_output=True, text=True, check=True).stdout
    assert out == str(tmp_path / "bin" / "python")
