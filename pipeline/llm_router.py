"""100% Free & Open-Source-First Multi-Provider AI Router v2 for Ki Daily.

Priority order (zero paid API usage by default):
  1. Groq free tier (Qwen 3.8 27B, GPT-OSS 120B/20B)
  2. Cloudflare Workers AI free tier (10,000 Neurons/day: Llama 3.3 70B,
     Qwen 3.8 27B, GPT-OSS 120B/20B, Gemma 4 26B, GLM 4.7 Flash, Mistral Small 3.1, Llama 4 Scout)
  3. Optional free/open-source channels when env key is set:
     - Cerebras Cloud (CEREBRAS_API_KEY)
     - SambaNova Cloud (SAMBANOVA_API_KEY)
     - NVIDIA NIM (NVIDIA_API_KEY)
     - Google AI Studio (GEMINI_API_KEY / GOOGLE_API_KEY)
     - Hugging Face Inference Router (HF_TOKEN)
     - Mistral AI (MISTRAL_API_KEY)
     - Cohere (COHERE_API_KEY)
     - GitHub Models (GITHUB_MODELS_TOKEN)
     - Self-hosted OpenAI-compatible Ollama/vLLM (LOCAL_LLM_BASE_URL)
  4. OpenRouter `:free` open-source models (Gemma 4, GLM 5.3, Nemotron 3.5/3 Ultra)
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from typing import Any

import requests

DEFAULT_TIMEOUT = 45
_STATE_PATH = Path(__file__).resolve().parent / ".llm_router_state.json"
_COOLDOWN_UNTIL: dict[tuple[str, str], float] = {}
_DEFAULT_RATE_LIMIT_COOLDOWN = 600.0
_AUTH_FAIL_COOLDOWN = 21600.0
_SERVER_FAIL_COOLDOWN = 180.0

FAST_CHAIN: tuple[tuple[str, str], ...] = (
    ("groq", "qwen/qwen3.8-27b"),
    ("groq", "openai/gpt-oss-20b"),
    ("cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
    ("cloudflare", "@cf/qwen/qwen3.8-27b"),
    ("cloudflare", "@cf/openai/gpt-oss-20b"),
    ("cloudflare", "@cf/google/gemma-4-26b-a4b-it"),
    ("cloudflare", "@cf/zai-org/glm-4.7-flash"),
    ("cloudflare", "@cf/mistralai/mistral-small-3.1-24b-instruct"),
    ("cloudflare", "@cf/meta/llama-4-scout-17b-16e-instruct"),
    ("cerebras", "qwen-3-32b"),
    ("sambanova", "Meta-Llama-3.3-70B-Instruct"),
    ("nvidia", "meta/llama-3.3-70b-instruct"),
    ("google_ai", "gemma-3-27b-it"),
    ("google_ai", "gemini-2.5-flash-lite"),
    ("huggingface", "Qwen/Qwen2.5-72B-Instruct"),
    ("mistral", "mistral-small-latest"),
    ("cohere", "command-a-03-2025"),
    ("github_models", "meta/Llama-3.3-70B-Instruct"),
    ("local_openai", "default"),
    ("openrouter", "google/gemma-4-26b-a4b-it:free"),
    ("openrouter", "google/gemma-4-31b-it:free"),
    ("openrouter", "z-ai/glm-5.3:free"),
    ("openrouter", "nvidia/nemotron-3.5-lightning:free"),
    ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
)

QUALITY_CHAIN: tuple[tuple[str, str], ...] = (
    ("groq", "openai/gpt-oss-120b"),
    ("groq", "qwen/qwen3.8-27b"),
    ("cloudflare", "@cf/openai/gpt-oss-120b"),
    ("cloudflare", "@cf/qwen/qwen3.8-27b"),
    ("cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
    ("cloudflare", "@cf/google/gemma-4-26b-a4b-it"),
    ("cloudflare", "@cf/mistralai/mistral-small-3.1-24b-instruct"),
    ("cloudflare", "@cf/zai-org/glm-4.7-flash"),
    ("cerebras", "qwen-3-32b"),
    ("sambanova", "Meta-Llama-3.3-70B-Instruct"),
    ("nvidia", "meta/llama-3.3-70b-instruct"),
    ("google_ai", "gemma-3-27b-it"),
    ("google_ai", "gemini-2.5-flash-lite"),
    ("huggingface", "Qwen/Qwen2.5-72B-Instruct"),
    ("mistral", "mistral-small-latest"),
    ("cohere", "command-a-03-2025"),
    ("github_models", "meta/Llama-3.3-70B-Instruct"),
    ("local_openai", "default"),
    ("openrouter", "google/gemma-4-31b-it:free"),
    ("openrouter", "google/gemma-4-26b-a4b-it:free"),
    ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
    ("openrouter", "z-ai/glm-5.3:free"),
)

_OPENAI_COMPAT_ENDPOINTS: dict[str, tuple[str, str]] = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "cerebras": ("https://api.cerebras.ai/v1/chat/completions", "CEREBRAS_API_KEY"),
    "sambanova": ("https://api.sambanova.ai/v1/chat/completions", "SAMBANOVA_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1/chat/completions", "NVIDIA_API_KEY"),
    "huggingface": ("https://router.huggingface.co/v1/chat/completions", "HF_TOKEN"),
    "mistral": ("https://api.mistral.ai/v1/chat/completions", "MISTRAL_API_KEY"),
    "cohere": ("https://api.cohere.com/compatibility/v1/chat/completions", "COHERE_API_KEY"),
    "github_models": ("https://models.github.ai/inference/chat/completions", "GITHUB_MODELS_TOKEN"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
}


def _utc_today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _model_key(provider: str, model: str) -> str:
    return f"{provider}/{model}"


def _load_state() -> dict[str, Any]:
    today = _utc_today()
    default: dict[str, Any] = {"date": today, "cooldowns": {}, "stats": {}}
    try:
        if _STATE_PATH.exists():
            data = json.loads(_STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                if data.get("date") != today:
                    data["date"] = today
                    data["stats"] = {}
                data.setdefault("cooldowns", {})
                data.setdefault("stats", {})
                return data
    except Exception:
        pass
    return default


def _save_state(state: dict[str, Any]) -> None:
    try:
        tmp = _STATE_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(_STATE_PATH))
    except Exception:
        pass


def _get_cooldown_until(provider: str, model: str, state: dict[str, Any]) -> float:
    mem = _COOLDOWN_UNTIL.get((provider, model), 0.0)
    persisted = float(state.get("cooldowns", {}).get(_model_key(provider, model), 0.0) or 0.0)
    return max(mem, persisted)


def _set_cooldown(provider: str, model: str, duration_s: float, state: dict[str, Any]) -> None:
    until = time.time() + max(1.0, float(duration_s))
    _COOLDOWN_UNTIL[(provider, model)] = until
    state.setdefault("cooldowns", {})[_model_key(provider, model)] = until


def _parse_retry_after(resp: requests.Response, default_s: float = _DEFAULT_RATE_LIMIT_COOLDOWN) -> float:
    raw = resp.headers.get("Retry-After")
    if not raw:
        return default_s
    try:
        val = float(raw.strip())
        return max(5.0, min(val, 86400.0))
    except Exception:
        return default_s


def _record_telemetry(
    state: dict[str, Any],
    provider: str,
    model: str,
    *,
    ok: bool,
    latency_ms: float,
    rate_limited: bool = False,
    error: str = "",
) -> None:
    stats = state.setdefault("stats", {})
    key = _model_key(provider, model)
    entry = stats.setdefault(
        key,
        {"calls": 0, "ok": 0, "fail": 0, "rate_limited": 0, "avg_latency_ms": 0.0, "last_error": ""},
    )
    prev_calls = int(entry.get("calls", 0))
    new_calls = prev_calls + 1
    entry["calls"] = new_calls
    if ok:
        entry["ok"] = int(entry.get("ok", 0)) + 1
        entry["last_error"] = ""
    else:
        entry["fail"] = int(entry.get("fail", 0)) + 1
        if rate_limited:
            entry["rate_limited"] = int(entry.get("rate_limited", 0)) + 1
        entry["last_error"] = error[:180]
    prev_avg = float(entry.get("avg_latency_ms", 0.0) or 0.0)
    entry["avg_latency_ms"] = round(((prev_avg * prev_calls) + latency_ms) / new_calls, 1)


def _apply_http_cooldown(provider: str, model: str, resp: requests.Response, state: dict[str, Any]) -> bool:
    code = resp.status_code
    if code == 429:
        _set_cooldown(provider, model, _parse_retry_after(resp), state)
        return True
    if code in (401, 402, 403, 404):
        _set_cooldown(provider, model, _AUTH_FAIL_COOLDOWN, state)
        return False
    if code >= 500:
        _set_cooldown(provider, model, _SERVER_FAIL_COOLDOWN, state)
        return False
    return False


def has_any_provider() -> bool:
    if os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID"):
        return True
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return True
    if os.environ.get("LOCAL_LLM_BASE_URL"):
        return True
    return any(bool(os.environ.get(env_key)) for _, env_key in _OPENAI_COMPAT_ENDPOINTS.values())


def _provider_configured(provider: str) -> bool:
    if provider == "cloudflare":
        return bool(os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID"))
    if provider == "google_ai":
        return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    if provider == "local_openai":
        return bool(os.environ.get("LOCAL_LLM_BASE_URL"))
    cfg = _OPENAI_COMPAT_ENDPOINTS.get(provider)
    return bool(cfg and os.environ.get(cfg[1]))


def _strip_noise(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL | re.IGNORECASE).strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _parse_json_payload(raw: Any, expect: str = "any") -> dict | list:
    if isinstance(raw, (dict, list)):
        if expect == "dict" and not isinstance(raw, dict):
            raise ValueError(f"JSON dict beklendi, {type(raw).__name__} geldi")
        if expect == "list" and not isinstance(raw, list):
            if isinstance(raw, dict):
                for key in ("items", "articles", "results"):
                    if isinstance(raw.get(key), list):
                        return raw[key]
            raise ValueError(f"JSON list beklendi, {type(raw).__name__} geldi")
        return raw

    text = _strip_noise(str(raw))
    try:
        parsed = json.loads(text)
    except Exception:
        if expect == "list":
            s, e = text.find("["), text.rfind("]")
            if s == -1 or e == -1:
                s, e = text.find("{"), text.rfind("}")
        elif expect == "dict":
            s, e = text.find("{"), text.rfind("}")
        else:
            obj_s, arr_s = text.find("{"), text.find("[")
            if arr_s != -1 and (obj_s == -1 or arr_s < obj_s):
                s, e = arr_s, text.rfind("]")
            else:
                s, e = obj_s, text.rfind("}")
        if s == -1 or e <= s:
            raise ValueError(f"JSON çıkarılamadı: {text[:180]!r}")
        parsed = json.loads(text[s : e + 1])

    return _parse_json_payload(parsed, expect=expect)


def _extract_openai_message_content(data: dict[str, Any], label: str) -> str:
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"{label}: boş choices")
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return content
    reasoning = msg.get("reasoning_content")
    if isinstance(reasoning, str) and reasoning.strip():
        cleaned = _strip_noise(reasoning)
        if cleaned:
            return cleaned
    raise RuntimeError(f"{label}: boş içerik")


def _call_openai_compat(
    provider: str,
    model: str,
    prompt: str,
    *,
    max_tokens: int,
    temperature: float,
    timeout_s: int,
    state: dict[str, Any],
) -> str:
    url, env_key = _OPENAI_COMPAT_ENDPOINTS[provider]
    key = os.environ.get(env_key, "").strip()
    if not key:
        raise RuntimeError(f"{env_key} tanımlı değil")

    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://daily.kibusiness.co"
        headers["X-Title"] = "Ki Business Daily"
    elif provider == "github_models":
        headers["Accept"] = "application/vnd.github+json"
        headers["X-GitHub-Api-Version"] = "2022-11-28"

    resp = requests.post(
        url,
        headers=headers,
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        },
        timeout=timeout_s,
    )
    if resp.status_code >= 400:
        _apply_http_cooldown(provider, model, resp, state)
    resp.raise_for_status()
    try:
        data = resp.json()
    except Exception as exc:
        _set_cooldown(provider, model, _AUTH_FAIL_COOLDOWN, state)
        raise RuntimeError(f"{provider}/{model}: JSON olmayan yanıt ({resp.headers.get('Content-Type', '')})") from exc
    if data.get("error"):
        raise RuntimeError(f"{provider}/{model}: {str(data['error'])[:250]}")
    return _extract_openai_message_content(data, f"{provider}/{model}")


def _extract_cloudflare_result(payload: dict[str, Any], model: str) -> Any:
    if not payload.get("success"):
        raise RuntimeError(f"cloudflare/{model}: {str(payload.get('errors'))[:250]}")
    res = payload.get("result")
    if res is None:
        raise RuntimeError(f"cloudflare/{model}: boş result")
    if isinstance(res, dict):
        if res.get("response") is not None:
            return res["response"]
        if res.get("choices"):
            return _extract_openai_message_content(res, f"cloudflare/{model}")
        raise RuntimeError(f"cloudflare/{model}: boş response/choices")
    return res


def _call_cloudflare(
    model: str, prompt: str, *, max_tokens: int, temperature: float, timeout_s: int, state: dict[str, Any]
) -> Any:
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if not (token and account):
        raise RuntimeError("Cloudflare kimlik bilgisi yok")

    resp = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        },
        timeout=timeout_s,
    )
    if resp.status_code >= 400:
        _apply_http_cooldown("cloudflare", model, resp, state)
    resp.raise_for_status()
    return _extract_cloudflare_result(resp.json(), model)


def _call_google_ai(
    model: str, prompt: str, *, max_tokens: int, temperature: float, timeout_s: int, state: dict[str, Any]
) -> str:
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY/GOOGLE_API_KEY tanımlı değil")
    resp = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
        headers={"Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        },
        timeout=timeout_s,
    )
    if resp.status_code >= 400:
        _apply_http_cooldown("google_ai", model, resp, state)
    resp.raise_for_status()
    data = resp.json()
    cands = data.get("candidates") or []
    parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    if not text:
        raise RuntimeError(f"google_ai/{model}: boş içerik")
    return text


def _call_local_openai(
    _model: str, prompt: str, *, max_tokens: int, temperature: float, timeout_s: int, state: dict[str, Any]
) -> str:
    base = (os.environ.get("LOCAL_LLM_BASE_URL") or "").strip().rstrip("/")
    if not base:
        raise RuntimeError("LOCAL_LLM_BASE_URL tanımlı değil")
    model = (os.environ.get("LOCAL_LLM_MODEL") or "qwen2.5:14b").strip()
    key = (os.environ.get("LOCAL_LLM_API_KEY") or "").strip()
    url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    resp = requests.post(
        url,
        headers=headers,
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        },
        timeout=timeout_s,
    )
    if resp.status_code >= 400:
        _apply_http_cooldown("local_openai", _model, resp, state)
    resp.raise_for_status()
    return _extract_openai_message_content(resp.json(), f"local_openai/{model}")


def _ordered_chain(mode: str, state: dict[str, Any]) -> list[tuple[str, str]]:
    base_chain = list(QUALITY_CHAIN if mode == "quality" else FAST_CHAIN)
    strategy = (os.environ.get("LLM_ROUTER_STRATEGY") or "priority").strip().lower()
    if strategy != "balanced":
        return base_chain
    stats = state.get("stats", {})
    return sorted(
        base_chain,
        key=lambda pair: (
            int(stats.get(_model_key(pair[0], pair[1]), {}).get("calls", 0)),
            base_chain.index(pair),
        ),
    )


def call_json(
    prompt: str,
    *,
    mode: str = "fast",
    expect: str = "any",
    max_tokens: int = 2048,
    temperature: float = 0.2,
    timeout_s: int = DEFAULT_TIMEOUT,
) -> dict | list:
    state = _load_state()
    chain = _ordered_chain(mode, state)
    now = time.time()
    errors: list[str] = []

    for provider, model in chain:
        if not _provider_configured(provider):
            continue
        if _get_cooldown_until(provider, model, state) > now:
            continue
        t0 = time.monotonic()
        try:
            if provider == "cloudflare":
                raw = _call_cloudflare(
                    model, prompt, max_tokens=max_tokens, temperature=temperature, timeout_s=timeout_s, state=state
                )
            elif provider == "google_ai":
                raw = _call_google_ai(
                    model, prompt, max_tokens=max_tokens, temperature=temperature, timeout_s=timeout_s, state=state
                )
            elif provider == "local_openai":
                raw = _call_local_openai(
                    model, prompt, max_tokens=max_tokens, temperature=temperature, timeout_s=timeout_s, state=state
                )
            else:
                raw = _call_openai_compat(
                    provider, model, prompt, max_tokens=max_tokens, temperature=temperature, timeout_s=timeout_s, state=state
                )
            parsed = _parse_json_payload(raw, expect=expect)
            _record_telemetry(state, provider, model, ok=True, latency_ms=(time.monotonic() - t0) * 1000.0)
            _save_state(state)
            return parsed
        except Exception as exc:  # noqa: BLE001
            latency_ms = (time.monotonic() - t0) * 1000.0
            msg = str(exc)
            is_429 = "429" in msg
            if isinstance(exc, requests.Timeout):
                _set_cooldown(provider, model, _SERVER_FAIL_COOLDOWN, state)
            _record_telemetry(state, provider, model, ok=False, latency_ms=latency_ms, rate_limited=is_429, error=msg)
            errors.append(f"{provider}/{model}: {msg[:140]}")
            continue

    _save_state(state)
    raise RuntimeError("Tüm ücretsiz/open-source AI sağlayıcıları başarısız: " + " | ".join(errors)[:1600])


def get_status_report() -> dict[str, Any]:
    state = _load_state()
    now = time.time()
    all_providers = list(dict.fromkeys(p for p, _ in FAST_CHAIN + QUALITY_CHAIN))
    configured = [p for p in all_providers if _provider_configured(p)]
    active_cooldowns = {
        k: round(v - now, 1)
        for k, v in state.get("cooldowns", {}).items()
        if isinstance(v, (int, float)) and v > now
    }
    return {
        "date": state.get("date"),
        "strategy": (os.environ.get("LLM_ROUTER_STRATEGY") or "priority").strip().lower(),
        "configured_providers": configured,
        "active_cooldowns_sec": active_cooldowns,
        "stats": state.get("stats", {}),
    }


def probe_providers() -> list[dict[str, Any]]:
    state = _load_state()
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for provider, model in FAST_CHAIN:
        if provider in seen or not _provider_configured(provider):
            continue
        seen.add(provider)
        t0 = time.monotonic()
        try:
            if provider == "cloudflare":
                raw = _call_cloudflare(
                    model, 'Return JSON only: {"ok": true}', max_tokens=40, temperature=0.0, timeout_s=20, state=state
                )
            elif provider == "google_ai":
                raw = _call_google_ai(
                    model, 'Return JSON only: {"ok": true}', max_tokens=40, temperature=0.0, timeout_s=20, state=state
                )
            elif provider == "local_openai":
                raw = _call_local_openai(
                    model, 'Return JSON only: {"ok": true}', max_tokens=40, temperature=0.0, timeout_s=20, state=state
                )
            else:
                raw = _call_openai_compat(
                    provider, model, 'Return JSON only: {"ok": true}', max_tokens=40, temperature=0.0, timeout_s=20, state=state
                )
            parsed = _parse_json_payload(raw, expect="dict")
            results.append(
                {
                    "provider": provider,
                    "model": model,
                    "ok": bool(parsed),
                    "latency_ms": round((time.monotonic() - t0) * 1000.0, 1),
                }
            )
        except Exception as exc:  # noqa: BLE001
            results.append(
                {
                    "provider": provider,
                    "model": model,
                    "ok": False,
                    "latency_ms": round((time.monotonic() - t0) * 1000.0, 1),
                    "error": str(exc)[:180],
                }
            )
    _save_state(state)
    return results


def _cli() -> None:
    import env_loader

    env_loader.load_env()
    parser = argparse.ArgumentParser(description="Ki Daily Open-Source AI Router v2")
    parser.add_argument("--status", action="store_true", help="Sağlayıcı, cooldown ve günlük istatistikleri yazdır")
    parser.add_argument("--probe", action="store_true", help="Her aktif sağlayıcıdan 1 modeli canlı test et")
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(probe_providers(), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(get_status_report(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _cli()
