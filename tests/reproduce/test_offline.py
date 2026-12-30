"""The offline replay must never reach a live LLM endpoint.

The E3 replay talks to its model only through `LocalCalls` / `mini.Model`, which
open HTTP connections with `urllib.request.urlopen` (there is no openai/anthropic
client in this path). The tests make that call, and raw sockets, raise.
"""
import socket
import sys
import tempfile
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MAKE = REPO / "experiments" / "make"


@pytest.fixture
def no_live(monkeypatch):
    calls = []

    def boom(*a, **k):
        calls.append(a)
        raise AssertionError("live LLM call attempted")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(socket.socket, "connect", boom)
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "AZURE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.syspath_prepend(str(MAKE))
    return calls


def test_offline_never_calls_live(no_live, monkeypatch, tmp_path):
    from journal import release

    source = MAKE / "results" / "paired"
    if not source.exists():
        pytest.skip("experiments/make/results/paired missing; run download_data.sh")
    # Without the OSM geodata cache the planner inputs differ from the originals;
    # the fallback keeps this test runnable. Faithful replay (and a clean PASS) needs OSM.
    monkeypatch.setenv("SYNTHPKG_ALLOW_NO_OSM", "1")
    try:
        release.replay(source, tmp_path / "out")
    except (ValueError, RuntimeError) as err:
        assert "live LLM call" not in str(err)
        assert "Measurement mismatch" in str(err) or "No matching offline response" in str(err)
    assert no_live == []


def test_replay_cache_miss_raises_without_live_call(no_live, tmp_path):
    from journal.refinement import LocalCalls

    root = tmp_path / "case_01"
    call = LocalCalls(root, "qwen3:14b", replay_only=True)
    # The existing message does not say "cache miss"; the frozen code is hash-checked, so
    # assert on what it says today.
    with pytest.raises(RuntimeError, match="No matching offline response"):
        call("verify-0", "prompt", {"x": 1})
    assert no_live == []


def test_replay_hit_is_served_from_disk(no_live, tmp_path):
    import hashlib
    import json

    from journal.common import save
    from journal.refinement import LocalCalls

    root = tmp_path / "case_01"
    call = LocalCalls(root, "qwen3:14b", replay_only=True)
    package = call.package("verify-0", "prompt", {"x": 1})
    key = hashlib.sha256(json.dumps(package, sort_keys=True).encode()).hexdigest()
    reply = {"model": "qwen3:14b", "done_reason": "stop", "message": {"content": "{}"},
             "prompt_eval_count": 1, "eval_count": 1}
    save(root / "calls" / "verify-0" / f"{key}.json", {"response": reply})
    call("verify-0", "prompt", {"x": 1})
    assert no_live == []
