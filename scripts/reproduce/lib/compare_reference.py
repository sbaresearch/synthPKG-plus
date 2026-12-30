#!/usr/bin/env python3
"""Informational only: does the fresh PKG-100 run reproduce the shipped one byte for byte?"""
import json
import sys
import zipfile
from pathlib import Path

run, repro_zip = Path(sys.argv[1]) / "social", sys.argv[2]
with zipfile.ZipFile(repro_zip) as z:
    names = z.namelist()
    ref = {n.split("/")[1]: json.loads(z.read(n))["sha256"] for n in names if n.startswith("reference/long") and n.endswith("receipt.json")}
    ref_merge = json.loads(z.read("reference/merge-run.json"))["sha256"]
same = sum(1 for k, v in ref.items() if (run / k / "receipt.json").exists()
           and json.loads((run / k / "receipt.json").read_text())["sha256"] == v)
merge = json.loads((run / "merge-run.json").read_text())["sha256"]
print(f"determinism: {same}/{len(ref)} person histories identical to the shipped reference; "
      f"merged RDF {'identical' if merge == ref_merge else 'DIFFERENT'} ({merge[:12]} vs {ref_merge[:12]})")
