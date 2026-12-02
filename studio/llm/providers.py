"""Swappable LLM providers. Each one turns (system, user) prompts into a parsed
JSON object. `available_llms()` returns them in priority order; the planner tries
each and falls back to the offline writer if none respond with valid JSON."""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request

from ..config import settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


def extract_json(text: str) -> dict:
    """Parse the first JSON object in an LLM reply (tolerates code fences/prose)."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise LLMError("no JSON object in reply")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        # common LLM slip: trailing commas
        cleaned = re.sub(r",\s*([}\]])", r"\1", text[start:end + 1])
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            raise LLMError(f"invalid JSON: {e}") from e


class BaseLLM:
    name = "base"

    def is_available(self) -> bool:
        raise NotImplementedError

    def complete_json(self, system: str, user: str) -> dict:
        raise NotImplementedError


class AnthropicLLM(BaseLLM):
    """Claude via the official SDK. Needs ANTHROPIC_API_KEY (or an `ant auth login` profile)."""
    name = "claude"

    def is_available(self) -> bool:
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("AVS_FORCE_CLAUDE")):
            return False
        try:
            import anthropic  # noqa: F401
            return True
        except ImportError:
            return False

    def complete_json(self, system: str, user: str) -> dict:
        import anthropic
        client = anthropic.Anthropic()
        kwargs = dict(
            model=settings.anthropic_model,
            max_tokens=32000,
            system=system,
            messages=[{"role": "user", "content": user}],
            thinking={"type": "adaptive"},
            output_config={"effort": "medium"},
        )
        try:
            # server-side refusal fallback (beta) so a policy decline is retried on another model
            with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"],
                                             fallbacks="default", **kwargs) as stream:
                msg = stream.get_final_message()
        except (TypeError, anthropic.BadRequestError) as e:
            log.info("fallbacks parameter not accepted (%s); retrying without it", e)
            with client.messages.stream(**kwargs) as stream:
                msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            raise LLMError("Claude declined this topic")
        text = "".join(getattr(b, "text", "") for b in msg.content if b.type == "text")
        return extract_json(text)


def _post_json(url: str, payload: dict, headers: dict | None = None, timeout: float = 600) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


class OllamaLLM(BaseLLM):
    """Local models through Ollama (free, offline). e.g. `ollama pull qwen2.5:7b`."""
    name = "ollama"

    def is_available(self) -> bool:
        try:
            with urllib.request.urlopen(settings.ollama_url + "/api/tags", timeout=2) as r:
                tags = json.loads(r.read().decode())
            names = [m.get("name", "") for m in tags.get("models", [])]
            if not names:
                return False
            if settings.ollama_model not in names:
                log.info("Ollama model %s not pulled; using %s", settings.ollama_model, names[0])
                settings.ollama_model = names[0]
            return True
        except Exception:
            return False

    def complete_json(self, system: str, user: str) -> dict:
        out = _post_json(settings.ollama_url + "/api/chat", {
            "model": settings.ollama_model, "stream": False, "format": "json",
            "options": {"temperature": 0.8, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        })
        return extract_json(out.get("message", {}).get("content", ""))


class OpenAICompatLLM(BaseLLM):
    """Any OpenAI-compatible chat endpoint (LM Studio, llama.cpp server, vLLM, Groq...)."""
    name = "openai_compat"

    def is_available(self) -> bool:
        return bool(settings.openai_base_url and settings.openai_model)

    def complete_json(self, system: str, user: str) -> dict:
        key = os.environ.get("AVS_OPENAI_API_KEY", "none")
        out = _post_json(settings.openai_base_url.rstrip("/") + "/chat/completions", {
            "model": settings.openai_model, "temperature": 0.8,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }, headers={"Authorization": f"Bearer {key}"})
        return extract_json(out["choices"][0]["message"]["content"])


ALL = {"claude": AnthropicLLM, "anthropic": AnthropicLLM, "ollama": OllamaLLM, "openai_compat": OpenAICompatLLM}


def available_llms() -> list[BaseLLM]:
    choice = settings.llm_provider.lower()
    if choice == "offline":
        return []
    order = [ALL[choice]()] if choice in ALL else [AnthropicLLM(), OllamaLLM(), OpenAICompatLLM()]
    found = []
    for llm in order:
        try:
            if llm.is_available():
                found.append(llm)
        except Exception as e:  # never let provider probing crash the app
            log.warning("LLM probe %s failed: %s", llm.name, e)
    return found
