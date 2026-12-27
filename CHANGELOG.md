# Changelog

## [1.0.0] - 2026-12-27
### Added
- **Non-Profit Open-Source Identity:** MIT License, `GOVERNANCE.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `/hakkinda`, and `/pro`.
- **100% Free & Open-Weight AI Router v2 (`pipeline/llm_router.py`):** Groq, Cloudflare Workers AI (including OpenAI-compatible `choices` extraction), GitHub Models, OpenRouter `:free`, plus optional Cerebras, SambaNova, NVIDIA NIM, Google AI Studio, Hugging Face, Mistral, Cohere, and self-hosted Ollama/vLLM (`LOCAL_LLM_BASE_URL`). Persistent cooldowns (`Retry-After`) and daily telemetry.
- **Self-Host Setup:** `.env.example`, `docker-compose.selfhost.yml`, and local `.env` fallbacks across `pipeline/`, `api/`, and `generator/`.
- **Free + Pro Supporter (`100 TRY/month`) Model:** Free core reading, 30-min live stream, morning/evening digests, and single filters; Pro multi-region/multi-topic combinations, keyword include/exclude rules, saved filter presets (`/me/filters`), and instant topic alerts strictly funding infrastructure and modest maintainer salary.
- **160 Verified RSS Feeds & Maintenance:** Replaced broken feeds, fixed `304 Not Modified` counting (`feeds_cached`), and added `db_maintenance.py`.
- **GitHub Actions CI (`.github/workflows/ci.yml`):** Automated syntax, unit test, RSS schema, and secret-hygiene checks.
