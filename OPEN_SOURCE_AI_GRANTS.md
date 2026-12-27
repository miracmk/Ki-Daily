# Ki Business Daily — Açık Kaynak AI Sağlayıcıları, Hibeler ve Kredi Programları Rehberi

> **Proje Tanımı:** Ki Business Daily, **MIT lisanslı açık kaynaklı, özelleştirilebilir bir haber derleme ve filtreleme motorudur**. Orijinal habercilik yapmaz; doğrulanmış RSS kaynaklarından gelen içerikleri açık ağırlıklı (open-weight) yapay zekâ modelleriyle Türkçe özetler, kategorize eder ve her haberde doğrudan orijinal kaynağa bağlantı verir. Temel kullanım tamamen ücretsizdir; gelişmiş çoklu filtreleme ve uyarı özellikleri, AI ve altyapı giderlerini finanse etmek için **aylık 100 ₺ Pro Destekçi** planıyla sunulur.

---

## 1. Anında Kullanılabilir Ücretsiz Open-Source AI Inference API'leri

Tüm aşağıdaki sağlayıcılar `/opt/ki-ecosystem/apps/Ki_Daily/pipeline/llm_router.py` (v2) içine doğrudan entegre edilmiştir. İlgili anahtarı `/opt/credentials/kidaily-pipeline.env` (`chmod 600`) dosyasına eklemeniz router'ın otomatik devreye alması için yeterlidir.

| Sağlayıcı | `.env` Anahtar Değişkeni | Ücretsiz Katman / Kota | Öncelikli Modeller | Durum |
|---|---|---|---|---|
| **Groq** | `GROQ_API_KEY` | Ücretsiz LPU geliştirici kotası (RPM/TPD limitli) | `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` | 🟢 Aktif |
| **Cloudflare Workers AI** | `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Günlük **10.000 Neuron** ücretsiz | `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `@cf/qwen/qwen3.8-27b`, `@cf/openai/gpt-oss-120b`, `@cf/google/gemma-4-26b-a4b-it`, `@cf/zai-org/glm-4.7-flash` | 🟢 Aktif |
| **OpenRouter (`:free`)** | `OPENROUTER_API_KEY` | Günlük 50 istek (hesapta $10 bakiye varsa 1.000/gün) | `google/gemma-4-26b-a4b-it:free`, `google/gemma-4-31b-it:free`, `z-ai/glm-5.3:free`, `nvidia/nemotron-3-ultra-550b-a55b:free` | 🟢 Aktif |
| **Cerebras Cloud** | `CEREBRAS_API_KEY` | Ücretsiz katmanda günde **1M token** | `qwen-3-32b` | 🟡 Anahtar bekleniyor |
| **SambaNova Cloud** | `SAMBANOVA_API_KEY` | Ücretsiz geliştirici API kotası | `Meta-Llama-3.3-70B-Instruct` | 🟡 Anahtar bekleniyor |
| **NVIDIA NIM** | `NVIDIA_API_KEY` | `build.nvidia.com` ücretsiz geliştirici kredisi | `meta/llama-3.3-70b-instruct` | 🟡 Anahtar bekleniyor |
| **Google AI Studio** | `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Ücretsiz tier (veri eğitimde kullanılabilir) | `gemma-3-27b-it`, `gemini-2.5-flash-lite` | 🟡 Ücretsiz proje anahtarı gerekli |
| **Hugging Face Router** | `HF_TOKEN` | Ücretsiz aylık serverless kredi (3DS kart doğrulama gerekebilir) | `Qwen/Qwen2.5-72B-Instruct` | 🟡 İsteğe bağlı |
| **Mistral AI** | `MISTRAL_API_KEY` | Experiment / ücretsiz katman (bölge/hesap uygunluğuna bağlı) | `mistral-small-latest` | 🟡 İsteğe bağlı |
| **Cohere** | `COHERE_API_KEY` | Trial key (kişisel/değerlendirme amaçlı) | `command-a-03-2025` | 🟡 İsteğe bağlı |
| **GitHub Models** | `GITHUB_MODELS_TOKEN` | GitHub PAT ile model çıkarımı | `meta/Llama-3.3-70B-Instruct` | 🟡 İsteğe bağlı |
| **Self-Hosted Ollama / vLLM** | `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL` | Sıfır API limiti (kendi GPU/CPU sunucunuz) | `qwen2.5:14b` vb. | 🟡 İsteğe bağlı |

> **Dengeleme Stratejisi:** `LLM_ROUTER_STRATEGY=balanced` ayarlanırsa `llm_router.py`, günlük çağrı sayısına göre yükü tüm aktif ücretsiz sağlayıcılar arasında eşit dağıtır (`priority` varsayılan olarak en hızlıdan başlar).

---

## 2. Halka Açık Hibeler & Vakıf Fonları (Kâr Amacı Gütmeyen / Açık Kaynak Odaklı)

Açık kaynaklı, kamuya açık bilgi erişimi ve şeffaf haber derleme aracı olarak başvurulabilecek geri ödemesiz (non-dilutive) hibe programları:

1. **NLnet Foundation (NGI0 Commons Fund / NGI0 Core)**
   - **Destek:** Avrupa Komisyonu destekli **€5.000 – €50.000+** geri ödemesiz R&D hibesi.
   - **Uygunluk:** Gerçek açık kaynak yazılım (OSI onaylı lisans — MIT uyumlu), açık standartlar (RSS, JSON, Web Push), gizlilik dostu mimari.
   - **Bağlantı:** `https://nlnet.nl/propose/`
2. **Mozilla Technology Fund (MTF) & Open Source Support (MOSS)**
   - **Destek:** Güvenilir yapay zekâ, şeffaflık, bilgi ekosistemi ve açık kaynaklı kamu yararı projelerine yönelik hibe ve burs çağrıları.
   - **Bağlantı:** `https://foundation.mozilla.org/`
3. **Sovereign Tech Agency / Prototype Fund**
   - **Destek:** Dijital kamu altyapısı ve açık kaynak araçlar için kamu destekli hibe programları (başvuru dönemleri ve ülke/AB ortaklığı şartları takip edilmelidir).
4. **Open Collective & GitHub Sponsors**
   - **Destek:** Şeffaf gelir/gider defteriyle topluluk bağışı ve kurumsal sponsorluk toplama.

---

## 3. Teknoloji Şirketlerinin Açık Kaynak & Startup Kredi Programları (Kâr Amacı Gütse de Başvurulabilenler)

Proje **aylık 100 ₺ Pro Destekçi** gibi sürdürülebilir bir gelir modeli barındırsa bile, açık kaynak veya erken aşama teknoloji projesi olarak aşağıdaki kredi programlarına başvurulabilir:

1. **Cloudflare for Open Source & Cloudflare for Startups**
   - **Kapsam:** Open-source projelere Pro/Business özellikleri + Startup programında **$10.000 – $350.000** arası Cloudflare kredisi (Workers, Workers AI, R2, DNS).
   - **Bağlantı:** `https://www.cloudflare.com/open-source/` · `https://www.cloudflare.com/forstartups/`
2. **AWS Activate (Founders & Portfolio)**
   - **Kapsam:** Self-funded projelere **$1.000** (Founders), hızlandırıcı/VC ortaklarıyla **$100.000 – $200.000**'a kadar kredi. **Amazon Bedrock** (Llama, Mistral, Claude vb.) model API kullanımlarında geçerlidir.
   - **Bağlantı:** `https://aws.amazon.com/activate/`
3. **Google for Startups Cloud Program (AI Tier)**
   - **Kapsam:** Yapay zekâ odaklı erken aşama projelere 2 yıl boyunca **$350.000**'a kadar Google Cloud, **Vertex AI** ve **Gemini API** kredisi.
   - **Bağlantı:** `https://cloud.google.com/startup`
4. **OpenAI Researcher Access / Codex Open Source Fund**
   - **Kapsam:** Açık kaynak geliştiriciler ve toplumsal etki / bilgi erişimi araştırmaları için API kredi hibeleri (genellikle **$1.000+**).
5. **Anthropic Claude for Startups**
   - **Kapsam:** Ortak programlar üzerinden başlangıç API kredileri ve öncelikli erişim.
6. **Groq for Startups**
   - **Kapsam:** Büyüyen projeler için hızlandırılmış LPU API kredi paketleri ve yükseltilmiş RPM/TPD limitleri.
7. **Altyapı & Gözlemlenebilirlik Sponsorlukları**
   - **Vercel / Supabase / Sentry / PostHog / DigitalOcean Open Source:** Açık kaynak projeler için ücretsiz veya indirimli barındırma ve hata/analitik kotaları.

---

## 4. Başvuru Öncesi Kontrol Listesi

- [x] `LICENSE` (MIT) dosyası repo kökünde mevcut.
- [x] `README.md` ve `/hakkinda` sayfasında projenin **açık kaynaklı, özelleştirilebilir bir haber derleyici** olduğu açıkça belirtildi.
- [x] `Pro Destekçi (100 ₺/ay)` gelirinin yalnızca AI, sunucu ve e-posta giderlerini finanse ettiği şeffaf biçimde belgelendi (`/pro`).
- [x] `LICENSE`, `README.md`, `OPEN_SOURCE_AI_GRANTS.md` ve güncel kod `github.com/miracmk/Ki-Daily` deposuna push edildi (tüm git geçmişi gizli anahtar taramasından temiz geçti).
- [x] GitHub deposu (`https://github.com/miracmk/Ki-Daily`) **Public** olarak doğrulandı (`private=false`).
- [x] `/hakkinda`, `/pro` ve `https://files.kibusiness.co/` canlı URL'leri başvuru açıklamalarına eklendi.

---

## 5. Hazır Başvuru Açıklaması Metinleri (Kopyala-Yapıştır)

### 5.1 English — Grant & Startup/OSS Credit Application Description

**Short Pitch (1–2 sentences):**
> **Ki Business Daily** (`https://daily.kibusiness.co`) is a **non-profit, MIT-licensed open-source customizable news aggregator and filtering engine** (`https://github.com/miracmk/Ki-Daily`). It does not produce original journalism; instead, it collects 160 verified RSS feeds across 12 regions and 25 topics, summarizes them using open-weight AI models, links directly to original publishers, and allocates its optional `100 TRY/month (~$3/mo)` Pro Supporter tier and grants strictly to operational infrastructure costs and modest maintainer salary (zero profit distribution).

**Full Application Description (NLnet NGI0 / Cloudflare OSS & Startups / AWS Activate / Google for Startups / OpenAI / Anthropic / Mozilla):**
- **Project Name:** Ki Business Daily
- **Legal / Operating Model:** Non-profit public-interest open-source software (zero investor dividends, zero ad tracking, zero data brokering)
- **License:** MIT Open Source (`https://github.com/miracmk/Ki-Daily`)
- **Governance & Transparency Charter:** `https://github.com/miracmk/Ki-Daily/blob/main/GOVERNANCE.md`
- **Security Policy:** `https://github.com/miracmk/Ki-Daily/blob/main/SECURITY.md`
- **Self-Host Compose:** `https://github.com/miracmk/Ki-Daily/blob/main/docker-compose.selfhost.yml`
- **Live App:** `https://daily.kibusiness.co`
- **Open-Source Identity & Architecture:** `https://daily.kibusiness.co/hakkinda`
- **Transparent Free / Pro Sustainability Model:** `https://daily.kibusiness.co/pro`
- **Public Documentation & Grant Pack:** `https://files.kibusiness.co`
- **Summary:** Ki Business Daily is a non-profit, open-source, customizable news curation and filtering engine built for transparent, ad-free access to global and regional business, legal, and technology news. It polls 160 verified RSS feeds with `ETag`/`If-Modified-Since` caching, classifies and summarizes items via a multi-provider open-weight AI router (Groq, Cloudflare Workers AI, GitHub Models, OpenRouter `:free`, plus optional Cerebras/SambaNova/NVIDIA/Google AI/Hugging Face/self-hosted Ollama), and always links back to the original publisher. Core reading, 30-minute live streams, and morning/evening digests are 100% free; advanced multi-region/multi-topic combinations, keyword include/exclude rules, and saved filter presets are offered under a low-cost Pro Supporter plan (`100 TRY/month`) strictly to cover AI inference quotas, VPS hosting, email delivery costs, and modest maintainer compensation.

### 5.2 Türkçe — Hibe & Kredi Başvuru Açıklaması

**Kısa Açıklama:**
> **Ki Business Daily** (`https://daily.kibusiness.co`), **kâr amacı gütmeyen (non-profit)**, MIT lisanslı açık kaynaklı, özelleştirilebilir bir haber derleme ve filtreleme motorudur (`https://github.com/miracmk/Ki-Daily`). Orijinal habercilik yapmaz; 12 bölge ve 25 konudaki 160 doğrulanmış RSS kaynağını açık ağırlıklı yapay zekâ modelleriyle özetler ve her haberde doğrudan orijinal kaynağa bağlantı verir. Temel kullanım tamamen ücretsizdir; Pro Destekçi (`100 ₺/ay`) katkıları ve hibeler yalnızca AI/sunucu giderleri ile aktif geliştirici maaşı için kullanılır, kâr dağıtımı yapılmaz (`https://daily.kibusiness.co/pro`).

**Başvuru Bağlantıları:**
- Canlı Uygulama: `https://daily.kibusiness.co`
- Açık Kaynak & Mimari Hakkında: `https://daily.kibusiness.co/hakkinda`
- Şeffaf Ücretsiz / Pro (100 ₺/ay) Finansman Modeli: `https://daily.kibusiness.co/pro`
- Non-Profit Yönetişim Tüzüğü: `https://github.com/miracmk/Ki-Daily/blob/main/GOVERNANCE.md`
- GitHub (MIT): `https://github.com/miracmk/Ki-Daily`
- İndirilebilir Rehber & Dokümanlar: `https://files.kibusiness.co`
