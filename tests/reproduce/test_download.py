"""download_data.sh: verify asset checksums, unpack, link into experiments/make/results."""
import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/reproduce/download_data.sh"
sys.path.insert(0, str(ROOT / "scripts"))

ASSETS = {
    "PKG-100.zip": {"PKG-100/PKG-100.nq.gz": b"g100", "PKG-100/PKG-100-reproduction.zip": b"r100"},
    "PKG-6x4.zip": {"PKG-6x4/PKG-6x4-reproduction.zip": b"r64", "PKG-6x4/assessment/responses.zip": b"resp"},
}


@pytest.fixture
def env(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    lines = []
    for name, members in ASSETS.items():
        with zipfile.ZipFile(dist / name, "w") as z:
            for member, data in members.items():
                z.writestr(member, data)
        lines.append(f"{hashlib.sha256((dist / name).read_bytes()).hexdigest()}  {name}")
    (tmp_path / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    e = dict(os.environ, SYNTHPKG_DATASETS=str(dist), SYNTHPKG_DATA_DIR=str(tmp_path / "data"), SYNTHPKG_SUMS=str(tmp_path / "SHA256SUMS"),
             SYNTHPKG_LINK_ROOT=str(tmp_path / "repo"))
    return tmp_path, e


def run(env_, *args):
    return subprocess.run(["bash", str(SCRIPT), *args], env=env_, capture_output=True, text=True)


def test_download_from_local_dir(env):
    tmp, e = env
    r = run(e, "--from", str(tmp / "dist"))
    assert r.returncode == 0, r.stderr
    assert (tmp / "data/PKG-100").is_dir()
    assert (tmp / "data/PKG-6x4").is_dir()
    link = tmp / "repo/experiments/make/results/pkg6x4/assessment/responses.zip"
    assert link.is_symlink() and link.read_bytes() == b"resp"
    assert (tmp / "repo/experiments/make/results/pkg-100-social/PKG-100.nq.gz").read_bytes() == b"g100"


def test_default_source_is_offline_datasets_dir(env):
    tmp, e = env
    r = run(e)
    assert r.returncode == 0, r.stderr
    assert (tmp / "data/PKG-100").is_dir() and (tmp / "data/PKG-6x4").is_dir()


def test_download_rejects_corrupt_file(env):
    tmp, e = env
    asset = tmp / "dist/PKG-6x4.zip"
    data = bytearray(asset.read_bytes())
    data[len(data) // 2] ^= 0xFF
    asset.write_bytes(bytes(data))
    r = run(e)
    assert r.returncode != 0
    assert "PKG-6x4.zip" in r.stderr


def test_package_zip_is_deterministic(tmp_path):
    from package_release import write_zip
    src = tmp_path / "s.bin"
    src.write_bytes(b"x" * 10)
    members = [("b/y.bin", src), ("a/x.bin", src)]
    out1, out2 = tmp_path / "1.zip", tmp_path / "2.zip"
    write_zip(out1, members)
    os.utime(src, (1, 1))
    write_zip(out2, members)
    assert out1.read_bytes() == out2.read_bytes()
    assert zipfile.ZipFile(out1).namelist() == ["a/x.bin", "b/y.bin"]
