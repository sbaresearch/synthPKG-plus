"""Small, bounded Responses API runner for fictional records. Exact request replay."""

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request

from .common import read, save
from .refinement import LocalCalls

MODEL = "gpt-5.4-mini-2026-03-17"
CAP = 5.0


def strict(obj):
    """Preserve the local response contract. Optional fields use JSON null."""
    if "const" in obj:
        return {"type": "string", "enum": [obj["const"]]}
    if "enum" in obj:
        return {"type": "string", "enum": obj["enum"]}
    if obj["type"] == "object":
        fields = {}
        for k, v in obj["properties"].items():
            fields[k] = strict(v)
            if k not in obj.get("required", []):
                fields[k] = {"anyOf": [fields[k], {"type": "null"}]}
        return dict(
            type="object",
            properties=fields,
            required=list(fields),
            additionalProperties=False,
        )
    if obj["type"] == "array":
        return dict(obj, items=strict(obj["items"]))
    return obj


def price(usage):
    return (0.75 * usage["input_tokens"] + 4.50 * usage["output_tokens"]) / 1e6


class Budget:
    """Atomic reservation ledger for one process. Failed requests stay reserved on uncertainty."""

    def __init__(self, out, *, max_attempts=1692):
        self.max_attempts = max_attempts
        self.lock = threading.Lock()
        self.path = out / "cost.json"
        self.data = (
            read(self.path)
            if self.path.exists()
            else {
                "used": 0.0,
                "reserved": {},
                "attempts": 0,
                "tokens_in": 0,
                "tokens_out": 0,
            }
        )

    def reserve(self, body, limit):
        with self.lock:
            d = self.data
            upper = price(dict(input_tokens=len(body) + 2000, output_tokens=limit))
            if (
                d["used"] + sum(d["reserved"].values()) + upper > CAP
                or d["attempts"] >= self.max_attempts
            ):
                raise RuntimeError("Cost or attempt ceiling reached")
            d["attempts"] += 1
            key = str(d["attempts"])
            d["reserved"][key] = upper
            save(self.path, d)
            return key

    def settle(self, key, usage=None):
        with self.lock:
            d = self.data
            d["reserved"].pop(key)
            if usage:
                d["used"] += price(usage)
                d["tokens_in"] += usage["input_tokens"]
                d["tokens_out"] += usage["output_tokens"]
            save(self.path, d)


class Api(LocalCalls):
    calendar_windows = True

    def __init__(self, root, budget=None):
        super().__init__(root, MODEL, replay_only=budget is None)
        self.budget = budget

    def request(self, stage, prompt, data):
        package = self.package(stage, prompt, data)
        form = package["format"]
        if form == "json":
            keys = (
                ["goals", "preferences", "priorities"]
                if stage == "goals"
                else ["routines", "travel", "illness"]
            )
            form = dict(
                type="object",
                properties={k: dict(type="string") for k in keys},
                required=keys,
            )
        response_format = dict(
            type="json_schema", name="study_records", strict=True, schema=strict(form)
        )
        cap = package["options"]["num_predict"]
        if stage in ("goals", "outline"):
            cap = 650
        elif stage.endswith("-meeting-0") or data.get("kind") in (
            "message",
            "meeting",
            "visit",
        ):
            cap = 5800
        elif data.get("kind") in ("trip", "health", "purchase", "booking"):
            cap = 2400
        return dict(
            model=self.model,
            store=False,
            reasoning={"effort": "none"},
            instructions=package["messages"][0]["content"]
            + " Supplied data are fictional. Use null for unused optional fields.",
            input=package["messages"][1]["content"],
            text={"format": response_format},
            max_output_tokens=cap,
        )

    def send(self, body, cap):
        for retry in range(5):
            ticket = self.budget.reserve(body, cap)
            req = urllib.request.Request(
                "https://api.openai.com/v1/responses",
                data=body,
                headers={
                    "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=200) as response:
                    result = json.load(response)
            except urllib.error.HTTPError as ex:
                error = json.loads(ex.read()).get("error", {})
                if ex.code in (400, 401, 403, 404, 429):
                    self.budget.settle(ticket)
                msg = f"HTTP {ex.code} {error.get('code')} {error.get('param')} {str(error.get('message', ''))[:260] if ex.code == 400 else ''}"
                if (
                    ex.code not in [429, 500, 502, 503, 504]
                    or error.get("code") == "insufficient_quota"
                    or retry == 4
                ):
                    raise RuntimeError(msg) from None
                time.sleep(min(60, 4 * (2**retry)))
                continue
            except (TimeoutError, urllib.error.URLError):
                if retry >= 2:
                    raise
                time.sleep(4 * (retry + 1))
                continue
            self.budget.settle(ticket, result["usage"])
            if result["model"] != self.model:
                raise ValueError("Unexpected API model")
            if result["status"] != "completed":
                raise RuntimeError(
                    "Incomplete response " + str(result.get("incomplete_details"))
                )
            raw = "".join(
                c["text"]
                for item in result["output"]
                for c in item.get("content", [])
                if c.get("type") == "output_text"
            )
            ans = json.loads(raw)
            for rec in ans.get("records", []):
                for k in list(rec):
                    if rec[k] is None:
                        del rec[k]
            return dict(model=self.model, usage=result["usage"], response=ans)
        raise RuntimeError("API request failed")

    def __call__(self, stage, prompt, data):
        payload = self.request(stage, prompt, data)
        body = json.dumps(
            payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        digest = hashlib.sha256(body).hexdigest()
        f = self.root / "responses" / stage / (digest + ".json")
        cached = f.exists()
        if cached:
            resp = read(f)
        else:
            if self.replay_only:
                raise ValueError("Missing API replay for " + str(f))
            t0 = time.monotonic()
            resp = self.send(body, payload["max_output_tokens"])
            resp.update(seconds=time.monotonic() - t0, key=digest)
            save(f, resp)
        if resp["key"] != digest or resp["model"] != self.model:
            raise ValueError("Wrong saved response")
        log = dict(
            stage=stage,
            key=digest,
            seconds=resp["seconds"],
            model=self.model,
            usage=resp["usage"],
            cached=cached,
        )
        with (self.root / "usage.jsonl").open("a") as out:
            out.write(json.dumps(log) + "\n")
        return resp["response"]
