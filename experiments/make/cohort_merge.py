"""Sorted RDF dataset union. Hash the uncompressed stream for portability across zlib versions."""
import argparse
from collections import Counter
import contextlib
import gzip
import hashlib
import heapq
import json
from pathlib import Path
import time
from cohort_generate import digest, stamp
from cohort_link import sources, NG
from longitudinal_run import write


def merge(root, target):
    tic,started = time.perf_counter(),stamp()
    _,folders=sources(root)
    paths = [folder/"history.nq" for folder in folders] + [root/"links.nq"]
    paths += [folder/"questions.nq" for folder in folders]
    for folder in folders:
        if digest(folder/"history.nq")!=json.loads((folder/"receipt.json").read_text())["sha256"]:
            raise ValueError(f"{folder.name} failed input verification")
    if digest(root/"links.nq")!=json.loads((root/"link-run.json").read_text())["sha256"]:
        raise ValueError("Unexpected shared meeting data")
    counts, graphnames = Counter(), {v.n3().encode():k for k,v in NG.items()}
    last = b""
    sha = hashlib.sha256()
    size = 0
    with contextlib.ExitStack() as stack:
        inputs=[stack.enter_context(f.open("rb")) for f in paths]
        output=stack.enter_context(target.open("wb"))
        gz=stack.enter_context(gzip.GzipFile(filename="",mode="wb",fileobj=output,compresslevel=5,mtime=0))
        pending=bytearray()
        for line in heapq.merge(*inputs):
            if line == last:
                continue
            if line < last or not line.endswith(b" .\n"):
                raise ValueError("Unsorted or malformed N-Quads")
            last = line
            counts[graphnames[line.rsplit(b" ",2)[1]]] += 1
            size += len(line)
            pending.extend(line)
            if len(pending)>1048576:
                sha.update(pending)
                gz.write(pending)
                pending.clear()
        if pending:
            sha.update(pending)
            gz.write(pending)
    result = dict(started_utc=started, finished_utc=stamp(), wall_s=time.perf_counter()-tic,
          bytes=size, gzip_bytes=target.stat().st_size, sha256=sha.hexdigest(),
          gzip_sha256=digest(target),named_graph_sizes=dict(counts), quads=sum(counts.values()))
    write(root/"merge-run.json",result)
    print(result)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("target",type=Path)
    args=parser.parse_args()
    merge(args.out,args.target)
