"""JSON writer with a content-addressed, replayable cache. No silent fallbacks."""

import hashlib
import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False))
    tmp.replace(path)


class Model:
    def __init__(self, path, model="gpt-5.4-mini", live=False):
        self.path = Path(path)
        self.model = model
        self.live = live
        self.calls = []

    def __call__(self, stage, prompt, data, limit):
        payload = {
            "model": self.model,
            "store": False,
            "instructions": prompt,
            "input": "Return a JSON object for these fictional data: "
            + json.dumps(data, sort_keys=True, ensure_ascii=False),
            "text": {"format": {"type": "json_object"}},
            "max_output_tokens": limit,
        }
        if self.model.startswith("gpt-5"):
            payload["reasoning"] = {"effort": "low"}
        body = json.dumps(payload, sort_keys=True).encode()
        key = hashlib.sha256(body).hexdigest()
        path = self.path / (stage + "-" + key + ".json")
        if not path.exists():
            if not self.live:
                raise RuntimeError(
                    f"No cached output for {stage}. Use --live to request generation."
                )
            if len(list(self.path.glob("*.json"))) >= 12:
                raise RuntimeError("Per-history pilot call limit reached")
            req = urllib.request.Request(
                "https://api.openai.com/v1/responses",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=165) as response:
                    result = json.load(response)
            except urllib.error.HTTPError as ex:
                error = json.loads(ex.read()).get("error", {})
                raise RuntimeError(
                    f"OpenAI HTTP {ex.code}, {error.get('code')}, {error.get('param')}"
                ) from None
            raw = "".join(
                c["text"]
                for item in result.get("output", [])
                for c in item.get("content", [])
                if c.get("type") == "output_text"
            )
            if result.get("status") != "completed":
                raise RuntimeError(
                    "Incomplete model response: "
                    + str(result.get("incomplete_details"))
                )
            reply = json.loads(raw)
            dump(
                path,
                {
                    "request": payload,
                    "response": reply,
                    "model": result["model"],
                    "usage": result["usage"],
                },
            )
        entry = json.loads(path.read_text())
        if "request" not in entry:
            # Offline release stores only generated outputs. The filename already
            # contains the full payload digest. Verify the digest at replay.
            if self.live or entry.get("request_sha256") != key:
                raise ValueError("Unsigned or mismatched replay entry")
        elif entry["request"] != payload:
            raise ValueError("Cached request mismatch")
        self.calls.append(
            {
                "stage": stage,
                "key": key,
                "model": entry["model"],
                "usage": entry["usage"],
            }
        )
        return entry["response"]
