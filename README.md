# Ki Business Daily

[![License: MIT](https://img.shields.io/badge/License-MIT-7a1f1f.svg)](./LICENSE)

**Ki Business Daily**, **MIT lisanslı açık kaynaklı, özelleştirilebilir bir haber derleme ve filtreleme motorudur**.

* **Ne Yapar?** 12 coğrafi bölge ve 25 ilgi alanındaki 56+ saygın RSS kaynağını periyodik olarak tarar, açık ağırlıklı (open-weight) yapay zekâ modelleriyle Türkçe özetler, kategorize eder ve her haberde **doğrudan orijinal kaynağa bağlantı** verir.
* **Ne Yapmaz?** Orijinal gazetecilik veya bağımsız haber odası yayını yapmaz; haberlerin tüm telif ve editoryal sorumluluğu orijinal kaynak yayıncılara aittir.

---

## Özellikler & Şeffaf Free / Pro Modeli

| Özellik | Ücretsiz (0 ₺) | Pro Destekçi (100 ₺ / ay) |
|---|---|---|
| 12 Bölge & 25 Konu Haber Akışı | ✅ | ✅ |
| 30 Dakikalık Canlı Akış (`/api/live.json`) | ✅ | ✅ |
| Sabah (08:30) & Akşam (22:30) E-posta Bülteni | ✅ | ✅ |
| Tekil Bölge veya Tekil Konu Filtreleme | ✅ | ✅ |
| Arşiv, RSS (`feed.xml`), `llms.txt` & Mobil/PWA | ✅ | ✅ |
| **Çoklu Bölge + Çoklu Konu Kombinasyon Filtresi** | — | ✅ |
| **Anahtar Kelime Dahil Et / Hariç Tut Filtresi** | — | ✅ |
| **Sunucuda Kayıtlı Filtre Profilleri (`/app-api/me/filters`)** | — | ✅ |
| **Konu Bazlı Anlık E-posta Uyarıları & Okuma Analitiği** | — | ✅ |

> **Neden Aylık 100 ₺ Pro Planı Var?**
> Pro Destekçi katkısı tamamen projenin **yapay zekâ çıkarım kotalarını, VPS/veritabanı barındırma ve e-posta dağıtım (SMTP/DKIM) maliyetlerini** finanse etmek için kullanılır. Sıfır reklam takibi, sıfır veri satışı.

---

## Mimari

```text
Ki_Daily/
├── pipeline/                  # Bağımsız RSS tarama, AI router ve yayın hattı
│   ├── sources.py             # 12 bölge + 25 konu doğrulanmış RSS kaynakları
│   ├── ingest.py              # ETag/If-Modified-Since (304) destekli tarama + sınıflandırma
│   ├── writer.py              # Kronolojik, tarafsız Türkçe özetleme
│   ├── live_sync.py           # 30 dk'da bir /api/live.json güncelleyici (e-posta tetiklemez)
│   ├── llm_router.py          # %100 Ücretsiz/OSS Çoklu AI Router v2 (Groq, CF Workers AI, OpenRouter :free, ...)
│   ├── quality_gate.py        # Kalite kapısı, kaynak çeşitliliği kotası, göreli zaman
│   └── rss_healthcheck.py     # Paralel RSS sağlık denetleyicisi
├── generator/                 # Statik HTML + JSON API + RSS + llms.txt derleyici (Jinja2)
├── api/                       # FastAPI abone, rol (newsletter/kbd/pro/editor/admin) ve filtre API'si
├── mobile/                    # Flutter (Android & iOS) mobil uygulaması
├── LICENSE                    # MIT Lisansı
└── OPEN_SOURCE_AI_GRANTS.md   # Ücretsiz AI API'leri, açık kaynak hibeleri & kredi rehberi
```

## Ücretsiz Open-Source AI Yönlendirici (`llm_router.py` v2)

Sistem varsayılan olarak **sıfır ücretli API** kullanır:
1. **Groq (Ücretsiz Kota):** `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`
2. **Cloudflare Workers AI (10.000 Neuron/gün):** `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `@cf/qwen/qwen3.8-27b`, `@cf/openai/gpt-oss-120b`, `@cf/google/gemma-4-26b-a4b-it`, `@cf/zai-org/glm-4.7-flash`
3. **OpenRouter `:free`:** `google/gemma-4-26b-a4b-it:free`, `google/gemma-4-31b-it:free`, `z-ai/glm-5.3:free`
4. **Opsiyonel Ücretsiz/OSS Kanallar (env anahtarı eklendiğinde otomatik aktif):** Cerebras, SambaNova, NVIDIA NIM, Google AI Studio, Hugging Face Router, Mistral, Cohere, GitHub Models, Self-hosted Ollama/vLLM (`LOCAL_LLM_BASE_URL`).

Sağlayıcı durumu ve canlı test için:
```bash
cd /opt/ki-ecosystem/apps/Ki_Daily/pipeline
./venv/bin/python3 llm_router.py --status
./venv/bin/python3 llm_router.py --probe
```

Halka açık vakıf hibeleri ve kredi programları için [OPEN_SOURCE_AI_GRANTS.md](./OPEN_SOURCE_AI_GRANTS.md) dosyasına bakın.
