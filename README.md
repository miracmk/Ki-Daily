# Ki Business Daily

[![License: MIT](https://img.shields.io/badge/License-MIT-7a1f1f.svg)](./LICENSE)
[![CI](https://github.com/miracmk/Ki-Daily/actions/workflows/ci.yml/badge.svg)](https://github.com/miracmk/Ki-Daily/actions/workflows/ci.yml)
[![Non-Profit](https://img.shields.io/badge/Model-Non--Profit%20Open%20Source-1f7a4c.svg)](./GOVERNANCE.md)

*Türkçe dokümantasyon için: [README.tr.md](./README.tr.md)*

**Ki Business Daily** is a **non-profit, MIT-licensed, open-source customizable news aggregation and filtering engine** live at [daily.kibusiness.co](https://daily.kibusiness.co).

* **What it does:** Polls 160 verified RSS feeds across 12 geographic regions and 25 topics, classifies and summarizes items using open-weight AI models, and **always links directly to the original publisher**.
* **What it does NOT do:** It does not operate as an independent newsroom or claim original journalism; all source copyrights remain with the original publishers.

---

## Non-Profit Financial Model (Zero Profit Distribution)

Core reading, 30-minute live streams, morning/evening digests, RSS/JSON feeds, and single-dimension filters are **100% free forever**.

| Feature | Free (0 TRY) | Pro Supporter (100 TRY / month) |
|---|---|---|
| 12 Regions & 25 Topics Feed | ✅ | ✅ |
| 30-Minute Live Stream (`/api/live.json`) | ✅ | ✅ |
| Morning (08:30) & Evening (22:30) Digests | ✅ | ✅ |
| Single Region or Single Topic Filter | ✅ | ✅ |
| Archive, RSS (`/feed.xml`), `/llms.txt` & Mobile/PWA | ✅ | ✅ |
| **Multi-Region + Multi-Topic Combination Filter** | — | ✅ |
| **Keyword Include / Exclude Rules** | — | ✅ |
| **Server-Synced Filter Presets (`/me/filters`)** | — | ✅ |
| **Instant Topic Alerts & Reading Analytics** | — | ✅ |

> **Where does 100 TRY/month (~$3/mo) go?**
> Per [GOVERNANCE.md](./GOVERNANCE.md), 100% of Pro Supporter contributions, donations, and grants are strictly allocated to **operational infrastructure costs** (AI inference quotas, VPS/database hosting, SMTP/DKIM email delivery) and **modest maintainer compensation (salary)** for active development and curation. Zero investor profit distribution, zero ad tracking, zero data brokering.

---

## 5-Minute Self-Host Quick Start

```bash
git clone https://github.com/miracmk/Ki-Daily.git
cd Ki-Daily
cp .env.example .env
# Add at least one free/open-weight AI key (e.g. GROQ_API_KEY, CLOUDFLARE_API_TOKEN, or LOCAL_LLM_BASE_URL)
docker compose -f docker-compose.selfhost.yml up -d --build
```

Run the pipeline manually:
```bash
python3 -m pip install -r pipeline/requirements.txt 2>/dev/null || python3 -m pip install requests feedparser
python3 pipeline/live_sync.py
```

---

## 100% Free & Open-Weight AI Router (`pipeline/llm_router.py`)

Ki Business Daily runs with zero paid LLM lock-in:
1. **Groq (Free Tier):** `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`
2. **Cloudflare Workers AI (10,000 free Neurons/day):** `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `@cf/qwen/qwen3.8-27b`, `@cf/openai/gpt-oss-120b`, `@cf/google/gemma-4-26b-a4b-it`, `@cf/zai-org/glm-4.7-flash`
3. **GitHub Models / OpenRouter `:free`:** `meta/Llama-3.3-70B-Instruct`, `google/gemma-4-26b-a4b-it:free`, `z-ai/glm-5.3:free`
4. **Optional Drop-In Providers:** Cerebras, SambaNova, NVIDIA NIM, Google AI Studio, Hugging Face Router, Mistral, Cohere, or **Self-Hosted Ollama / vLLM** (`LOCAL_LLM_BASE_URL`).

Features persistent cooldowns (`429 Retry-After`), daily UTC telemetry, and `priority` / `balanced` routing (`LLM_ROUTER_STRATEGY`).

---

## Architecture

```text
Ki-Daily/
├── pipeline/                  # RSS ingestion, OSS AI router v2, writer & maintenance
├── generator/                 # Static HTML, RSS 2.0, JSON API, sitemap & llms.txt builder
├── api/                       # FastAPI subscriber, role (newsletter/kbd/pro/editor/admin) & filter API
├── mobile/                    # Flutter (Android & iOS) mobile app
├── docs/archive/              # Historical planning notes
├── GOVERNANCE.md              # Non-profit public-interest charter & budget rules
├── SECURITY.md                # Responsible disclosure & security architecture
├── CONTRIBUTING.md            # Contribution guide & local test commands
├── OPEN_SOURCE_AI_GRANTS.md   # Grants, credits & application pack
├── docker-compose.selfhost.yml
└── .env.example
```

---

## Links & Documentation
* **Live App:** [daily.kibusiness.co](https://daily.kibusiness.co) · [About](/hakkinda) · [Pro Supporter](/pro)
* **Public Docs & Embeds:** [files.kibusiness.co](https://files.kibusiness.co)
* **Governance & Security:** [GOVERNANCE.md](./GOVERNANCE.md) · [SECURITY.md](./SECURITY.md) · [CHANGELOG.md](./CHANGELOG.md)
* **Grants & Credits Guide:** [OPEN_SOURCE_AI_GRANTS.md](./OPEN_SOURCE_AI_GRANTS.md)
