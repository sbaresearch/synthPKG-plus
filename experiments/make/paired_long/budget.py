"""One shared spending ceiling across all cases, with offline replay by default."""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path

import full_behaviour as fb
from journal.common import read


class BatchMeter(fb.Meter):
    def __init__(self, path, live):
        super().__init__(path, live)
        self.batch = Path(
            os.environ.get("LONG_BATCH_DIR", path.parent.parent)
        ).resolve()
        if path.resolve().parent.parent != self.batch:
            raise ValueError("Output must be an immediate child of LONG_BATCH_DIR")
        self.batch.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def transaction(self):
        with (self.batch / ".budget.lock").open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.entries = read(self.path) if self.path.exists() else []
            yield

    def start(self, key, model, body, limit):
        with self.transaction():
            spent = sum(
                x["usd"]
                for path in self.batch.glob("*/provider/spending.json")
                for x in read(path)
            )
            reserve = fb.cross.cost(
                model, dict(input_tokens=len(body) + 3000, output_tokens=limit)
            )
            if spent + reserve > fb.CAP:
                raise RuntimeError("Combined budget reached")
            super().start(key, model, body, limit)

    retry = start

    def finish(self, *args):
        with self.transaction():
            super().finish(*args)
