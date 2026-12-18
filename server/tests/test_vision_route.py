"""The vision call goes to OpenRouter when its key is set, else to the Anthropic API."""
import importlib
import types

import anthropic


def _capture(monkeypatch, env):
    for k in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "JODGATI_VISION_MODEL"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    from jodgati.vision import llm
    llm = importlib.reload(llm)
    seen = {}

    class Fake:
        def __init__(self, **kw):
            seen["client"] = kw
            self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self.create))

        def create(self, **kw):
            seen["request"] = kw
            text = '```json\n{"legible": true, "text": "6204-2RS C3", "part_numbers": ["6204-2RS C3"], "brand": null}\n```'
            return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=text)])

    monkeypatch.setattr(anthropic, "Anthropic", Fake)
    out = llm._call("markings", b"not really a jpeg", "p.jpg")
    importlib.reload(llm)
    return out, seen


def test_openrouter_route_uses_its_model_ids_and_fallback_list(monkeypatch):
    out, seen = _capture(monkeypatch, {"OPENROUTER_API_KEY": "or-test"})
    assert seen["client"]["base_url"] == "https://openrouter.ai/api" and seen["client"]["api_key"] == "or-test"
    req = seen["request"]
    assert req["model"] == "anthropic/claude-opus-5.5" and "betas" not in req
    assert req["extra_body"] == {"fallbacks": [{"model": "anthropic/claude-sonnet-5.5"}]}
    assert req["output_config"]["format"]["type"] == "json_schema"
    assert out["part_numbers"] == ["6204-2RS C3"]  # JSON inside a code fence still parses


def test_anthropic_route_is_unchanged(monkeypatch):
    _, seen = _capture(monkeypatch, {"ANTHROPIC_API_KEY": "sk-test"})
    assert "base_url" not in seen["client"]
    assert seen["request"]["model"] == "claude-opus-5-5" and seen["request"]["fallbacks"] == "default"
