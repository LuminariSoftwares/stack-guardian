"""model.cpu_offload: a model Ollama split between GPU and CPU is reported, like the PROCESSOR column of `ollama ps`."""
import json

from stack_guardian import cli, core, parsers

GIB = 1024 ** 3


def _snap(*models, kind="ollama"):
    ep = {"url": "http://127.0.0.1:11434", "kind": kind, "error": None, "running": list(models)}
    return {"schema": 1, "taken_at": "2026-10-10T20:00:00+00:00",
            "nodes": {"gpu-box": {"reachable": True, "ollama": [ep]}}}


def _offload(snapshot, ctx=None):
    found = core.run_all(core.load_checks(cli.DEFAULT_CHECKS_DIR), snapshot, ctx or {})
    return [f for f in found if f["code"] == "model.cpu_offload"]


def test_parser_keeps_total_size_and_context_length():
    body = json.dumps({"models": [{"name": "qwen3:8b", "size": 9 * GIB, "size_vram": 4 * GIB,
                                   "context_length": 32768, "expires_at": ""}]})
    [m] = parsers.parse_ollama_ps(body)
    assert m["size"] == 9 * GIB and m["size_vram"] == 4 * GIB and m["context_length"] == 32768


def test_parser_leaves_size_out_when_ollama_does_not_send_it():
    [m] = parsers.parse_ollama_ps(json.dumps({"models": [{"name": "phi3"}]}))
    assert m == {"name": "phi3", "size_vram": 0, "expires_at": ""}


def test_split_model_is_a_warn_with_the_gpu_share():
    [f] = _offload(_snap({"name": "qwen3:8b", "size": 9 * GIB, "size_vram": 4 * GIB + GIB // 2,
                          "context_length": 32768, "expires_at": ""}))
    assert f["level"] == "WARN" and f["node"] == "gpu-box"
    assert "qwen3:8b" in f["summary"] and "50% GPU" in f["evidence"][0] and "32768" in f["evidence"][0]


def test_model_entirely_on_cpu_is_info():
    [f] = _offload(_snap({"name": "nomic-embed-text", "size": GIB, "size_vram": 0, "expires_at": ""}))
    assert f["level"] == "INFO" and "100% CPU" in f["evidence"][0]


def test_model_fully_in_vram_or_without_size_is_quiet():
    assert _offload(_snap({"name": "a", "size": 9 * GIB, "size_vram": 9 * GIB, "expires_at": ""},
                          {"name": "b", "size_vram": 4 * GIB, "expires_at": ""})) == []


def test_threshold_is_configurable():
    model = {"name": "qwen3:8b", "size": 10 * GIB, "size_vram": 9 * GIB, "expires_at": ""}
    assert [f["level"] for f in _offload(_snap(model))] == ["WARN"]
    assert _offload(_snap(model), {"offload_gpu_min_pct": 90}) == []


def test_openai_endpoints_are_not_judged():
    assert _offload(_snap({"name": "x", "size": 9 * GIB, "size_vram": 0, "expires_at": ""}, kind="openai")) == []
