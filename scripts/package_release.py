#!/usr/bin/env python3
"""Build the release assets PKG-100.zip and PKG-6x4.zip plus SHA256SUMS.

Usage: package_release.py --source <PKG-Generator-code checkout> --out dist/

Maintainer tool; needs the private upstream study checkout.

Zips are reproducible: sorted entries, fixed timestamps, stored (inputs are
already compressed), so SHA256SUMS is stable across rebuilds. Frozen dataset
files are copied byte for byte and checked against the manifests shipped in git
(experiments/make/results/*/SHA256SUMS*) before anything is written.
"""
import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "experiments/make/results"
EPOCH = (2020, 1, 1, 0, 0, 0)
TRACES = "PKG-100-reproduction.zip", "comparison/pkg100-release-traces.json"


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_zip(out, members):
    """members: [(archive_name, local_path)] -> deterministic stored zip."""
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, path in sorted(members):
            info = zipfile.ZipInfo(name, EPOCH)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            with open(path, "rb") as src, z.open(info, "w", force_zip64=True) as dst:
                while chunk := src.read(1 << 20):
                    dst.write(chunk)


def check_manifest(manifest, base, names):
    """Fail fast unless every named file under base matches the shipped manifest."""
    sums = {}
    for line in Path(manifest).read_text().splitlines():
        digest, _, name = line.partition("  ")
        sums[name] = digest
    for name in names:
        if name not in sums:
            sys.exit(f"{name}: not listed in {manifest}")
        if sha256(base / name) != sums[name]:
            sys.exit(f"{name}: SHA-256 differs from {manifest}")
        print(f"verified {name} against {Path(manifest).parent.name}/{Path(manifest).name}")


def build(source, out, scratch):
    res = Path(source) / "make-study/results"
    out.mkdir(parents=True, exist_ok=True)
    social, six = res / "pkg-100-social", res / "pkg6x4"
    f100 = ["PKG-100.nq.gz", "PKG-100-reproduction.zip"]
    f64 = ["PKG-6x4-reproduction.zip", "PKG-6x4-coordinated.zip", "assessment/responses.zip"]
    check_manifest(RESULTS / "pkg-100-social/SHA256SUMS", social, f100)
    check_manifest(RESULTS / "pkg6x4/SHA256SUMS.txt", six, f64)
    traces = scratch / "pkg100-release-traces.json"
    zname, member = TRACES
    with zipfile.ZipFile(res / "pkg-100" / zname) as z:
        traces.write_bytes(z.read(member))
    m100 = [(f"PKG-100/{n}", social / n) for n in f100]
    m100 += [("PKG-100/SHA256SUMS", social / "SHA256SUMS"),
             ("PKG-100/evidence/pkg100-release-traces.json", traces)]
    m64 = [(f"PKG-6x4/{n}", six / n) for n in f64]
    write_zip(out / "PKG-100.zip", m100)
    write_zip(out / "PKG-6x4.zip", m64)
    lines = [f"{sha256(out / n)}  {n}" for n in ("PKG-100.zip", "PKG-6x4.zip")]
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    import tempfile
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, default=Path("dist"))
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as t:
        build(a.source, a.out, Path(t))


if __name__ == "__main__":
    main()
