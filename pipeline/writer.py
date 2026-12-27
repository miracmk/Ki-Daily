"""relevant raw_items'ı alır: önce son 48 saatteki açık haberlerle AYNI
OLAY mı diye eşleştirir (hızlı/ucuz sağlayıcı zinciri) — eşleşme varsa
mevcut makaleyi yeni bilgiyle GÜNCELLER (kaliteli sağlayıcı zinciri),
eşleşme yoksa taslak yazıp editoryal geçişten geçirip YENİ makale olarak
ekler.

Dakikada-1 canlı takip cron'u ile kullanıldığında (vardiya=None) her item
için o anki saate göre hangi sonraki yayın penceresine (Sabah/Akşam)
gireceği otomatik hesaplanır.

Model sağlayıcıları: Hermes'in kendi cron'u ile Claude Code CLI/oturumu
AYNI Pro hesap kotasını paylaştığı için (2026-09-03'te tespit edildi —
dakikalık cron oturum limitini tüketti) `claude` CLI (OpenRouter'daki
Claude modelleri DAHİL — ücretli) EN SON ÇARE olarak kullanılır.

Ana yol: FREE_CHAIN — OpenRouter/Gemini/Groq/Cloudflare/Ollama Cloud'un
ÜCRETSİZ modellerinden, her sağlayıcıdan ~5 tane, güçlüden zayıfa "tur"
(round-robin) sırasıyla denenir: önce her sağlayıcının EN GÜÇLÜ modeli
sırayla denenir, hepsi başarısız olursa her sağlayıcının 2. güçlü modeline
geçilir, vb. Zincirin tamamı (25 deneme) başarısız olursa ancak o zaman
yerel `claude` CLI'ye (VPS Pro/API) düşülür.

İstisna: Sabah/Akşam Ajansı'nın (run_agency.py, günde 2 kez) editoryal
düzeltme adımı düşük hacimli olduğu için özel olarak ÖNCE Claude Opus
(yerel CLI) dener, ancak o da başarısız olursa FREE_CHAIN'e düşer —
bkz. edit_article/update_existing_article'daki use_claude_opus parametresi.
Dakikalık canlı takipte (live_check.py) bu parametre KULLANILMAZ (False)
ki Pro kotası sık çağrıyla tükenmesin.

Dayanıklılık: her item kendi try/except'i içinde. Bir haberin herhangi bir
LLM çağrısı (eşleştirme/draft/edit) başarısız olursa o item 'relevant'
durumunda kalır (sonraki koşuda tekrar denenir), diğer item'lar etkilenmez.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, time as dtime

import requests

import db
from env_loader import load_env

OG_IMAGE_RE = re.compile(
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', re.IGNORECASE
)
IMAGE_FETCH_TIMEOUT = 8
LLM_TIMEOUT = 25  # düşük tutulur: yavaş/askıda kalan bir sağlayıcı tüm
# zinciri geciktirmesin, hızla bir sonrakine düşülsün (asla çökmeden/
# takılmadan ilerleme ilkesi — bkz. modül docstring'i).
CLAUDE_BIN = shutil.which("claude") or "/usr/bin/claude"
CLAUDE_TIMEOUT = 45  # Opus gerçek (uzun) editoryal görevlerde 90s'nin
# üstüne çıkabiliyor — Sabah/Akşam Ajansı onlarca haberi tek koşuda işlerken
# bu, toplam süreyi saatlere çıkarabilir. Aşılırsa free chain'e düşülür.

# Her sağlayıcının ÜCRETSİZ modelleri, güçlüden zayıfa (5 tur). Tur 1 =
# her sağlayıcının en güçlü modeli, tur 5 = en zayıfı. Model ID'leri
# 2026-09'da /models uçlarından doğrulandı; sağlayıcı tarafında
# değişebilir — biri geçersiz olursa o deneme sadece başarısız olur,
# zincir bir sonraki sağlayıcıya/tura geçer.
FREE_TIERS: list[list[tuple[str, str]]] = [
    [
        ("openrouter", "google/gemma-4-31b-it:free"),
        ("openrouter", "google/gemma-4-26b-a4b-it:free"),
        ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
    ],
]

MATCH_WINDOW_HOURS = 48
SABAH_CUTOFF = dtime(9, 30)
AKSAM_CUTOFF = dtime(23, 0)

DRAFT_PROMPT = """Sen Ki Business Daily için profesyonel bir muhabirsin.
Aşağıdaki ham kaynak metinden, ulusal/uluslararası basın kalitesinde,
tarafsız ve öz bir haber yaz. Kaynağı olduğu gibi kopyalama, kendi
cümlelerinle yeniden yaz; olgulara sadık kal, uydurma detay ekleme.

Bölge: {bolge}
Kaynak adı: {source_name}
Kaynak başlık: {title}
Kaynak içerik/özet: {content}

Sadece şu JSON ile cevap ver, başka hiçbir metin ekleme:
{{"headline": "<kısa çarpıcı başlık>", "ozet": "<1-2 cümlelik özet>", "detay": "<3-6 cümlelik tam haber metni>"}}
"""

EDIT_PROMPT = """Sen Ki Business Daily'nin baş editörüsün. Aşağıdaki taslak
haberi, ulusal/uluslararası yayın kalitesine getirmek için editoryal
geçişten geçir: dil/akıcılık, tarafsızlık, tekrar temizliği, başlık
çarpıcılığı. Olguları DEĞİŞTİRME, sadece yazım kalitesini yükselt.

Taslak:
{draft_json}

Sadece düzeltilmiş halini aynı JSON şemasıyla döndür:
{{"headline": "...", "ozet": "...", "detay": "..."}}
"""

MATCH_PROMPT = """Aşağıda yeni gelen bir ham haber ile son {window}saatte
arşive yazılmış makale başlıkları var. Yeni haber, listedeki makalelerden
BİRİYLE AYNI OLAY/GELİŞEN HABER mi (aynı olayın devamı, güncellemesi,
düzeltmesi, yeni detayı)? Sadece konu benzerliği YETMEZ — aynı somut
olay/gelişme olmalı. Emin değilsen eşleşme YOK say.

Yeni haber başlığı: {title}
Yeni haber içeriği: {summary}

Aday makaleler (id: başlık — özet):
{candidates}

Sadece şu JSON ile cevap ver, başka hiçbir şey yazma:
{{"match_id": <eşleşen id (integer)> veya null}}
"""

UPDATE_PROMPT = """Sen Ki Business Daily'nin baş editörüsün. Aşağıdaki
YAYINDAKİ/ARŞİVDEKİ haber, yeni gelen bilgiyle güncellenecek (gelişen
haber). Eski haberi temel al, yeni bilgiyi tutarlı ve tekrarsız şekilde
entegre et. Olayın gelişimini yansıt (ör. "başlangıçta X denmişti, şimdi
Y netleşti" gibi bir ima gerekmiyor, sadece güncel/doğru hali yaz).

Mevcut haber:
Başlık: {old_headline}
Özet: {old_ozet}
Detay: {old_detay}

Yeni gelen bilgi (kaynak: {source_name}):
{new_content}

Sadece şu JSON ile cevap ver, başka hiçbir şey yazma:
{{"headline": "...", "ozet": "...", "detay": "..."}}
"""


def _extract_json(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"JSON bulunamadı: {text[:200]!r}")
    return json.loads(text[start:end + 1])


def _call_openrouter(prompt: str, model: str) -> dict:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY yok")
    resp = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1500,
            "temperature": 0.4,
        },
        timeout=LLM_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("error"):
        raise RuntimeError(f"openrouter/{model}: {str(data['error'])[:300]}")
    return _extract_json(data["choices"][0]["message"]["content"])


def _call_gemini(prompt: str, model: str) -> dict:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY yok")
    resp = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": key},
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=LLM_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("error"):
        raise RuntimeError(f"gemini/{model}: {str(data['error'])[:300]}")
    return _extract_json(data["candidates"][0]["content"]["parts"][0]["text"])


def _call_groq(prompt: str, model: str) -> dict:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY yok")
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
            "max_tokens": 1500,
        },
        timeout=LLM_TIMEOUT,
    )
    resp.raise_for_status()
    return _extract_json(resp.json()["choices"][0]["message"]["content"])


def _call_cloudflare(prompt: str, model: str) -> dict:
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not (token and account):
        raise RuntimeError("Cloudflare kimlik bilgisi yok")
    resp = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
        headers={"Authorization": f"Bearer {token}"},
        json={"messages": [{"role": "user", "content": prompt}], "temperature": 0.4},
        timeout=LLM_TIMEOUT,
    )
    resp.raise_for_status()
    payload = resp.json()
    if not payload.get("success"):
        raise RuntimeError(f"cloudflare/{model}: {str(payload.get('errors'))[:300]}")
    content = payload["result"]["response"]
    return content if isinstance(content, dict) else _extract_json(content)


def _call_ollama_cloud(prompt: str, model: str) -> dict:
    key = os.environ.get("OLLAMA_API_KEY")
    if not key:
        raise RuntimeError("OLLAMA_API_KEY yok")
    resp = requests.post(
        "https://ollama.com/api/chat",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False},
        timeout=LLM_TIMEOUT,
    )
    resp.raise_for_status()
    return _extract_json(resp.json()["message"]["content"])


_PROVIDER_FN = {
    "openrouter": _call_openrouter,
    "gemini": _call_gemini,
    "groq": _call_groq,
    "cloudflare": _call_cloudflare,
    "ollama_cloud": _call_ollama_cloud,
}


def _call_claude_cli(prompt: str, model: str) -> dict:
    """En son çare: yerel `claude` CLI (VPS Pro/API). Ücretli/kota
    paylaşımlı olduğu için sadece FREE_CHAIN tamamen tükendiğinde veya
    açıkça istendiğinde (Sabah/Akşam Ajansı editoryal adımı) kullanılır.
    """
    clean_env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    result = subprocess.run(
        [CLAUDE_BIN, "-p", prompt, "--model", model, "--output-format", "json",
         "--max-turns", "1", "--no-session-persistence", "--allowedTools", ""],
        capture_output=True, text=True, timeout=CLAUDE_TIMEOUT, env=clean_env,
    )
    try:
        payload = json.loads(result.stdout)
    except Exception:  # noqa: BLE001
        raise RuntimeError(f"claude CLI exit={result.returncode}: {result.stderr[:400]}") from None
    if result.returncode != 0 or payload.get("is_error") or payload.get("subtype") != "success":
        raise RuntimeError(f"claude CLI ({model}): {str(payload.get('result'))[:400]}")
    return _extract_json(payload["result"])


def call_llm_free_chain(prompt: str) -> dict:
    """100% ücretsiz open-source AI router (Groq → Cloudflare Workers AI → OpenRouter :free)."""
    import llm_router

    res = llm_router.call_json(prompt, mode="quality", expect="dict", max_tokens=1600, temperature=0.35, timeout_s=45)
    if not isinstance(res, dict):
        raise ValueError(f"Beklenen JSON dict değil: {type(res).__name__}")
    return res


def call_llm_editorial(prompt: str, use_claude_opus: bool) -> dict:
    """Düşük kotalı editoryal geçiş: agy (gemini-3.8-flash-medium) → free chain."""
    return call_llm_free_chain(prompt)


def draft_article(item: dict) -> dict:
    prompt = DRAFT_PROMPT.format(
        bolge=item["bolge"] or "Türkiye",
        source_name=item["source_name"] or item["source_feed"],
        title=item["title_raw"],
        content=item["content_raw"] or item["title_raw"],
    )
    return call_llm_free_chain(prompt)


def edit_article(draft: dict, use_claude_opus: bool = False) -> dict:
    prompt = EDIT_PROMPT.format(draft_json=json.dumps(draft, ensure_ascii=False))
    return call_llm_editorial(prompt, use_claude_opus)


def compute_vardiya(now: datetime | None = None) -> str:
    """Şu anki saate göre bu haberin bir sonraki hangi yayın penceresine
    (Sabah 09:30 / Akşam 23:00) gireceğini hesaplar."""
    now = now or datetime.now().astimezone()
    t = now.time()
    if SABAH_CUTOFF <= t < AKSAM_CUTOFF:
        return "Akşam"
    return "Sabah"


def find_matching_article(conn, item: dict) -> int | None:
    """Son MATCH_WINDOW_HOURS saatteki aynı bölgedeki açık/yayınlanmış
    makalelerle bu ham haberin aynı olay olup olmadığını kontrol eder.

    Eşleşme yoksa veya kontrol başarısız olursa None döner — item her
    zaman YENİ makale olarak işlenmeye devam edebilir, pipeline durmaz.
    """
    try:
        cutoff = int(time.time()) - MATCH_WINDOW_HOURS * 3600
        rows = conn.execute(
            """SELECT id, headline, ozet FROM articles
               WHERE bolge=? AND created_at>=? AND status IN ('written','published')
               ORDER BY created_at DESC LIMIT 25""",
            (item["bolge"], cutoff),
        ).fetchall()
        if not rows:
            return None
        candidates = "\n".join(f"- id={r['id']}: {r['headline']} — {r['ozet']}" for r in rows)
        prompt = MATCH_PROMPT.format(
            window=MATCH_WINDOW_HOURS,
            title=item["title_raw"],
            summary=(item["content_raw"] or "")[:1000],
            candidates=candidates,
        )
        result = call_llm_free_chain(prompt)
        match_id = result.get("match_id")
        return int(match_id) if match_id else None
    except Exception as exc:  # noqa: BLE001 - eşleşme kontrolü başarısızsa yeni makale say
        print(f"[writer] eşleşme kontrolü hatası (yeni makale olarak işlenecek): {exc}", file=sys.stderr)
        return None


def update_existing_article(conn, article_id: int, item: dict, use_claude_opus: bool = False) -> None:
    old = conn.execute("SELECT * FROM articles WHERE id=?", (article_id,)).fetchone()
    if old is None:
        raise ValueError(f"Güncellenecek makale bulunamadı: id={article_id}")

    prompt = UPDATE_PROMPT.format(
        old_headline=old["headline"], old_ozet=old["ozet"], old_detay=old["detay"],
        source_name=item["source_name"] or item["source_feed"],
        new_content=item["content_raw"] or item["title_raw"],
    )
    merged = call_llm_editorial(prompt, use_claude_opus)

    extra_sources = json.loads(old["extra_sources"] or "[]")
    extra_sources.append({"source_name": item["source_name"], "url": item["link"], "at": int(time.time())})

    conn.execute(
        """UPDATE articles SET headline=?, ozet=?, detay=?, updated_at=?, extra_sources=?
           WHERE id=?""",
        (
            merged.get("headline", old["headline"]), merged.get("ozet", old["ozet"]),
            merged.get("detay", old["detay"]), int(time.time()),
            json.dumps(extra_sources, ensure_ascii=False), article_id,
        ),
    )


def fetch_og_image(article_url: str | None) -> str | None:
    """Kaynağın gerçek makale sayfasından og:image çeker (gerçek haber
    görseli — yapay üretim DEĞİL, çünkü gerçek bir olayı yanlış temsil etme
    riski var). Best-effort: her türlü hata None döner, ASLA raise etmez."""
    if not article_url:
        return None
    try:
        resp = requests.get(
            article_url,
            timeout=IMAGE_FETCH_TIMEOUT,
            headers={"User-Agent": "KiDailyBot/1.0 (+https://daily.kibusiness.co)"},
        )
        resp.raise_for_status()
        match = OG_IMAGE_RE.search(resp.text[:200_000])
        return match.group(1) if match else None
    except Exception as exc:  # noqa: BLE001 - görsel bulunamaması yazımı engellemesin
        print(f"[writer] og:image çekme hatası ({article_url}): {exc}", file=sys.stderr)
        return None


BATCH_WRITE_PROMPT = """Sen Ki Business Daily'nin baş editörüsün. Aşağıdaki {count} ham haberi, ulusal/uluslararası iş dünyası basını kalitesinde tek seferde Türkçe habere dönüştür.

KURALLAR:
1. SADECE ekonomi, finans, iş dünyası, e-ticaret, hukuk/regülasyon, teknoloji/AI, enerji ve jeopolitik haberlerini yaz.
2. Spor/maç, magazin, yerel cinayet/kaza/adli vaka ise "skip": true döndür.
3. Başlık (headline) ASLA kelime ortasında kesilmemeli, tam, çarpıcı ve yazım hatasız olmalı (ör. "milyarder", "yamaç").
4. "ozet": 1-2 net cümle. "detay": 3-5 cümlelik olgusal, tekrarsız, akıcı Türkçe haber metni. Uydurma detay ekleme.
5. "bolge": Haberdeki olayın gerçek bölgesi (<TR|USA|UK|EU|DE|FR|MNE|RS|RU|ASIA|UAE_MENA|LATAM>).
6. TERİM SÖZLÜĞÜ: yield->getiri, inflation->enflasyon, interest rate->faiz oranı, antitrust->rekabet/tekel karşıtı, merger->birleşme, acquisition->satın alma, tariff->gümrük vergisi, IPO->halka arz, VC->girişim sermayesi, compliance->uyum.

Ham Haberler:
{items_text}

Sadece şu JSON dizisiyle cevap ver (başka hiçbir metin ekleme):
[{{"id": 123, "skip": false, "bolge": "TR", "headline": "...", "ozet": "...", "detay": "..."}}]
"""


def _is_duplicate_headline(title: str, recent_token_sets: list[set[str]]) -> bool:
    tokens = {w for w in re.findall(r"[a-zçğıöşü0-9]{3,}", (title or "").lower())}
    if len(tokens) < 3:
        return False
    for prev in recent_token_sets:
        if not prev:
            continue
        jaccard = len(tokens & prev) / len(tokens | prev)
        if jaccard >= 0.55:
            return True
    recent_token_sets.append(tokens)
    return False


def _write_batch_agy(items: list[dict], batch_size: int = 6) -> dict[int, dict]:
    import llm_router

    out: dict[int, dict] = {}
    if not items or not llm_router.has_any_provider():
        return out

    for i in range(0, len(items), batch_size):
        chunk = items[i : i + batch_size]
        lines = []
        for it in chunk:
            summary = re.sub(r"<[^>]+>", " ", it.get("content_raw") or "")
            summary = re.sub(r"\s+", " ", summary).strip()[:500]
            lines.append(
                f"- id={it['id']} | bolge_hint={it.get('bolge') or 'TR'} | kaynak={it.get('source_name') or ''} "
                f"| baslik={it.get('title_raw') or ''} | ozet={summary}"
            )
        prompt = BATCH_WRITE_PROMPT.format(count=len(chunk), items_text="\n".join(lines))
        try:
            parsed = llm_router.call_json(prompt, mode="quality", expect="list", max_tokens=4000, temperature=0.35, timeout_s=75)
            for entry in parsed:
                if isinstance(entry, dict) and "id" in entry:
                    try:
                        out[int(entry["id"])] = entry
                    except (TypeError, ValueError):
                        continue
        except Exception as exc:  # noqa: BLE001
            print(f"[writer] batch oss_llm hatası: {exc}", file=sys.stderr)
    return out


def run(vardiya: str | None = None, limit: int = 24, use_claude_opus: bool = False) -> dict:
    """Düşük kotalı, toplu (batched) haber yazımı.

    - 3 günden eski 'relevant' birikintiyi temizler.
    - Son 48 saatteki başlıklarla yerel Jaccard tekrar kontrolü yapar (0 LLM kotası).
    - Kalanları 6'şarlı gruplar halinde ücretsiz open-source AI router ile yazar.
    """
    import llm_router

    load_env()
    db.init_db()

    stats = {"attempted": 0, "written": 0, "updated": 0, "failed": 0}

    if not llm_router.has_any_provider():
        print("[writer] Hiçbir ücretsiz AI sağlayıcı anahtarı bulunamadı — writer adımı atlanıyor.", file=sys.stderr)
        return stats

    conn = db.connect()
    try:
        # 1) Expire stale 'relevant' backlog older than 3 days
        stale_cutoff = int(time.time()) - 3 * 86400
        conn.execute(
            "UPDATE raw_items SET status='irrelevant', relevance_reason='stale_relevant' WHERE status='relevant' AND fetched_at < ?",
            (stale_cutoff,),
        )
        conn.commit()

        rows = conn.execute(
            "SELECT * FROM raw_items WHERE status='relevant' ORDER BY fetched_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        if not rows:
            return stats

        # 2) Load recent 48h headlines for zero-cost local deduplication
        since = int(time.time()) - MATCH_WINDOW_HOURS * 3600
        recent_rows = conn.execute(
            "SELECT headline FROM articles WHERE created_at >= ?", (since,)
        ).fetchall()
        recent_token_sets = [
            {w for w in re.findall(r"[a-zçğıöşü0-9]{3,}", (r["headline"] or "").lower())}
            for r in recent_rows
        ]

        to_write: list[dict] = []
        for row in rows:
            item = dict(row)
            if _is_duplicate_headline(item.get("title_raw") or "", recent_token_sets):
                conn.execute(
                    "UPDATE raw_items SET status='irrelevant', relevance_reason='duplicate_local' WHERE id=?",
                    (item["id"],),
                )
                continue
            to_write.append(item)
        conn.commit()

        if not to_write:
            return stats

        import quality_gate
        to_write = quality_gate.apply_source_diversity_cap(to_write, max_per_source=3)

        sira_cache: dict[str, int] = {}

        def _next_sira(target: str) -> int:
            if target not in sira_cache:
                row = conn.execute(
                    "SELECT COALESCE(MAX(sira), 0) AS m FROM articles WHERE vardiya=? AND status='written'",
                    (target,),
                ).fetchone()
                sira_cache[target] = row["m"]
            sira_cache[target] += 1
            return sira_cache[target]

        # 3) Batch write via free open-source LLM router (6 items per call)
        batch_map = _write_batch_agy(to_write, batch_size=6) if llm_router.has_any_provider() else {}

        for item in to_write:
            stats["attempted"] += 1
            try:
                final = batch_map.get(item["id"])
                if final is None:
                    # Single-item fallback only if batch missed it
                    draft = draft_article(item)
                    final = edit_article(draft, use_claude_opus=use_claude_opus)

                if final.get("skip"):
                    conn.execute(
                        "UPDATE raw_items SET status='irrelevant', relevance_reason='editorial_skip' WHERE id=?",
                        (item["id"],),
                    )
                    conn.commit()
                    continue

                headline = (final.get("headline") or "").strip()
                ozet = (final.get("ozet") or "").strip()
                detay = (final.get("detay") or "").strip()
                ok_q, q_reason = quality_gate.validate_article(headline, ozet, detay)
                if not ok_q:
                    raise ValueError(f"kalite eşiği altında ({q_reason})")

                bolge = final.get("bolge") or item["bolge"] or "TR"
                target_vardiya = vardiya or compute_vardiya()
                sira = _next_sira(target_vardiya)
                image_url = fetch_og_image(item["link"])

                conn.execute(
                    """INSERT INTO articles
                       (raw_item_id, headline, ozet, detay, image_url, source_name, source_url,
                        bolge, ilgi_alani, sira, vardiya, status, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?, 'written', ?)""",
                    (
                        item["id"], headline, ozet, detay,
                        image_url, item["source_name"] or item["source_feed"], item["link"], bolge,
                        item["ilgi_alani"], sira, target_vardiya, int(time.time()),
                    ),
                )
                conn.execute("UPDATE raw_items SET status='written' WHERE id=?", (item["id"],))
                conn.commit()
                stats["written"] += 1

            except Exception as exc:  # noqa: BLE001
                print(f"[writer] item {item.get('id')} yazım hatası: {exc}", file=sys.stderr)
                conn.execute(
                    "UPDATE raw_items SET error_note=? WHERE id=?",
                    (str(exc)[:2000], item["id"]),
                )
                conn.commit()
                stats["failed"] += 1
                continue
    finally:
        conn.close()

    return stats


if __name__ == "__main__":
    vardiya_arg = sys.argv[1] if len(sys.argv) > 1 else None
    result_stats = run(vardiya_arg)
    print(json.dumps(result_stats, ensure_ascii=False))
    db.log_run(vardiya_arg, "writer", True, json.dumps(result_stats, ensure_ascii=False))
