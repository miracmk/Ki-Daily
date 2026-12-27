# Ki Daily — Gerçek Zamanlı Google Sheets Senkronu + Genişletilmiş Profil Alanları

> Durum: UYGULAMAYA HAZIR TEKNİK SPESİFİKASYON.
> Kaynak: Fable analiz raporu (2026-09-05) + Sonnet doğrulaması (mevcut kod okundu, canlı DB ve
> credential durumu doğrulandı).
> Bu plan `PLAN_KONSOLIDE_5_DALGA.md`'nin (Büyük Dalga A-H, tamamı kodlandı ve doğrulandı)
> **üzerine** gelir; onu değiştirmez. Numaralandırma o plandan bağımsızdır (§1, §2).
> **Uygulayıcı: Sonnet (koordinatör) — Haiku ajanı YOK.** Kod parçaları kopyala-yapıştır
> uygulanabilir olacak şekilde tamdır.
> Hedef repo kökü: `/opt/ki-ecosystem/apps/Ki_Daily/`

---

## 0. Ön koşullar ve doğrulanmış canlı durum

Aşağıdakiler bu planın yazımı sırasında **canlı sistemde doğrulandı** (varsayım değil):

| Bulgu | Durum | Doğrulama |
|---|---|---|
| `/opt/credentials/kidaily-gsheets.json` | **VAR** (2.3K, mod 600) | `ls -la` |
| `admin_settings.gsheets_spreadsheet_id` | **DOLU** (`1WeApgRIyAkQ84zRknChgkz5SIpKGaJPauOkx8E1_6lc`) | canlı DB sorgusu |
| `google-api-python-client==2.108.0`, `google-auth==2.29.0` | `api/requirements.txt`'de kurulu | dosya okundu |
| `subscribers` mevcut kolonları | `id, email, status, consent_text_version, confirmed_at, unsubscribed_at, created_at, updated_at, personalize, reminder_sent_at, digest_mode` | `PRAGMA table_info` |
| Gerçek abone sayısı | **2** — `6 / kibusiness.global@gmail.com / active / v1` ve `13 / aysegulyvs@icloud.com / active / legacy-n8n` | canlı DB sorgusu |
| Admin dashboard'da abone **listesi tablosu** | **YOK** — dashboard yalnızca agregat sayaç gösteriyor (`admin_dashboard.py:70-130`); abone bazlı veri sadece CSV/xlsx/Sheets dışa aktarımlarında | `grep "<th>"` — yalnız send_jobs ve engagement tabloları |

**§0-K1..K6 mimari sabitleri (PLAN_KONSOLIDE_5_DALGA.md §0) aynen geçerlidir:** SQLite, ORM yok,
migration aracı yok, kuyruk yok, yeni container yok, yeni Python bağımlılığı yok (Dalga H'nin
`openpyxl` + `google-api-python-client` istisnaları zaten mevcut — **bu plan hiçbir yeni bağımlılık
getirmiyor**), tek kimlik mekanizması HMAC token, arka plan işleri `fastapi.BackgroundTasks`.

**Kritik sıra:** §2 (profil alanları) satır formatını değiştirdiği için, §1 (senkron) modülü §2'nin
paylaşılan `sheet_row_for()` yardımcısını kullanır. **Bu yüzden §2.2.1 (exports.py refactor) her iki
bölümün de ortak ön koşuludur ve İLK uygulanır.** Uygulama sırası:

```
§2.2.1 (exports.py: SHEET_HEADER + sheet_row_for + get_subscriber_for_export)
  → §2.2.2 (db.py: 4 yeni kolon)
  → §1.2 (gsheets_sync.py yeni modül)
  → §1.3 (subs.py handler entegrasyonu)   ⟵ §2.2.3 ile AYNI dosya, tek seferde düzenle
  → §2.2.3 (subs.py: SubscribeRequest + INSERT)
  → §2.2.4..§2.2.8 (me.py, integrations.py, base.html, hesap.html)
  → tek `docker compose up -d --build api` + tek `python3 generator/build.py`
```

---

# §1 — Gerçek Zamanlı Google Sheets Senkronizasyonu

## §1.1 Kapsam

**Amaç:** Bir abone onaylandığında (`/confirm/{token}`) veya bültenden çıktığında
(`POST /unsubscribe/{token}`), Google Sheets'teki "Newsletter Subs" tablosu **anında** (arka plan
görevi, ~1 sn içinde) güncellenir. Owner'ın manuel "tam export" düğmesine basmasına gerek kalmaz.

**Kapsam içi:**
- Yeni modül `api/app/gsheets_sync.py` — tek abone bazında satır ekleme/taşıma.
- `subs.py`'deki iki handler'a `background_tasks.add_task(...)` eklenmesi.
- "Çıkış" olayında satırın `Subscribed` sekmesinden **fiziksel olarak silinip** `Unsubscribed`
  sekmesine eklenmesi (gerçek "geçiş" hissi, mevcut tam-export'un ürettiği sekme yapısıyla birebir
  uyumlu).
- Yeniden aktivasyon (unsubscribed → pending → active) durumunda ters yönlü geçiş.

**Kapsam DIŞI (bilinçli kararlar):**
- `POST /subscribe` (ilk `pending` kayıt) için **senkron YAPILMAZ.** KVKK veri minimizasyonu: henüz
  double opt-in onayı vermemiş bir e-posta adresi üçüncü taraf (Google) sistemine yazılmaz. Senkron
  yalnız `confirm` sonrası başlar.
- **Retry / kuyruk YOK** (K6). Kaçan bir senkron, mevcut
  `POST /app-api/admin/integrations/gsheets/export` tam-export endpoint'iyle telafi edilir — bu
  endpoint bu planda **aynen korunur** ve resmi olarak "yedek/telafi aracı" rolüne alınır.
- `bounced` durumu için senkron yok (bounce işleyicisi `send.py`/bounce tarayıcısında; ayrı iş).
- Notion için gerçek zamanlı senkron yok (yalnız Sheets; Notion tam-export olarak kalır).

**Mevcut kodun korunması:** `integrations.py:export_to_gsheets` (satır 192-310) **satır satır
korunur**; yalnızca §2.2.6'da header/row üretimi paylaşılan yardımcıya devredilir.

---

## §1.2 Yeni dosya: `api/app/gsheets_sync.py`

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/gsheets_sync.py` (YENİ DOSYA)

Tasarım notları:
- Google kütüphaneleri **fonksiyon içinde** import edilir (`integrations.py:217-225` deseni) —
  kütüphane yoksa modül import'u çökmez, senkron sessizce devre dışı kalır.
- `sync_subscriber_to_sheets` **hiçbir koşulda exception fırlatmaz** —
  `subs.py:_send_webhook_notification` (satır 18-55) felsefesiyle aynı: dış hata asla abonelik
  akışını bozmaz.
- `deleteDimension` **sheetId** (sayısal) ister, sekme adı değil → `_get_sheet_id()` gerekli.
- E-posta sütunu `SHEET_HEADER`'da **B** kolonudur (`id`=A, `email`=B). Bu sıra §2.2.1'de
  sabitlenir ve **değiştirilmemelidir** — `_find_row_by_email` buna bağlıdır.

```python
"""
Google Sheets gerçek zamanlı tek-abone senkronu.

PLAN_SYNC_VE_PROFIL.md §1

integrations.py:export_to_gsheets ile ilişki:
  - export_to_gsheets  = admin tetikli TAM export (clear + update). Yedek/telafi aracı, KORUNUR.
  - bu modül           = confirm/unsubscribe anında TEK satır ekleme/taşıma (arka plan görevi).
Her ikisi de exports.py'deki SHEET_HEADER / sheet_row_for() ile AYNI satır formatını üretir.

Mimari sabitler (§0-K6): yeni bağımlılık yok (google-api-python-client Dalga H'de zaten kurulu),
kuyruk yok, retry yok. Hata halinde sessiz kalır ve tam export ile telafi edilir.
"""
import logging
from pathlib import Path
from typing import Optional, List, Any

logger = logging.getLogger(__name__)

GSHEETS_CREDS_PATH = Path("/opt/credentials/kidaily-gsheets.json")
GSHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

SHEET_SUBSCRIBED = "Subscribed"
SHEET_UNSUBSCRIBED = "Unsubscribed"

# SHEET_HEADER'da e-posta kolonunun harfi (id=A, email=B). _find_row_by_email buna bağlı.
EMAIL_COLUMN_LETTER = "B"


# ============================================================================
# Servis ve düşük seviye yardımcılar
# ============================================================================

def _get_sheets_service():
    """
    Google Sheets API servisi döndür. Credential/kütüphane yoksa None.
    HİÇBİR ZAMAN exception fırlatmaz (arka plan görevi — 503 fırlatmak anlamsız).
    """
    try:
        if not GSHEETS_CREDS_PATH.exists():
            logger.debug(f"gsheets_sync: credential yok ({GSHEETS_CREDS_PATH}), senkron atlandı")
            return None

        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_service_account_file(
            str(GSHEETS_CREDS_PATH), scopes=GSHEETS_SCOPES
        )
        # cache_discovery=False: googleapiclient'ın dosya tabanlı discovery cache'i
        # container içinde yazılabilir dizin arar ve uyarı üretir.
        return build("sheets", "v4", credentials=creds, cache_discovery=False)
    except ImportError:
        logger.warning("gsheets_sync: google-api-python-client kurulu değil, senkron atlandı")
        return None
    except Exception as e:
        logger.warning(f"gsheets_sync: servis oluşturulamadı: {e}")
        return None


def _get_spreadsheet_id() -> str:
    """admin_settings.gsheets_spreadsheet_id — boşsa ''."""
    try:
        from .routers.send import get_admin_settings
        return (get_admin_settings().get("gsheets_spreadsheet_id") or "").strip()
    except Exception as e:
        logger.warning(f"gsheets_sync: spreadsheet_id okunamadı: {e}")
        return ""


def _ensure_sheet(service, spreadsheet_id: str, sheet_name: str) -> None:
    """
    Sekme yoksa oluştur. Zaten varsa Google 400 döner — yoksayılır
    (integrations.py:280-286 ile aynı savunmacı desen).
    """
    try:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": sheet_name}}}]},
        ).execute()
        logger.info(f"gsheets_sync: '{sheet_name}' sekmesi oluşturuldu")
    except Exception:
        pass  # sekme zaten var


def _get_sheet_id(service, spreadsheet_id: str, sheet_name: str) -> Optional[int]:
    """
    Sekme adından sayısal sheetId'yi çöz. deleteDimension bunu ister (sekme adını kabul etmez).
    Bulunamazsa None.
    """
    try:
        meta = service.spreadsheets().get(
            spreadsheetId=spreadsheet_id, fields="sheets.properties(sheetId,title)"
        ).execute()
        for sh in meta.get("sheets", []):
            props = sh.get("properties", {})
            if props.get("title") == sheet_name:
                return props.get("sheetId")
        logger.warning(f"gsheets_sync: '{sheet_name}' sekmesi bulunamadı")
        return None
    except Exception as e:
        logger.warning(f"gsheets_sync: sheetId çözülemedi ({sheet_name}): {e}")
        return None


def _find_row_by_email(service, spreadsheet_id: str, sheet_name: str, email: str) -> Optional[int]:
    """
    Sekmedeki e-posta kolonunu (B) tarar, e-postanın bulunduğu **1 tabanlı satır numarasını**
    döndürür (header satırı 1'dir, ilk veri satırı 2). Bulunamazsa None.

    Karşılaştırma lower()+strip() ile yapılır — Sheets'e elle girilmiş büyük harfli
    adresler de yakalanır.
    """
    try:
        target = (email or "").lower().strip()
        if not target:
            return None

        resp = service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id,
            range=f"'{sheet_name}'!{EMAIL_COLUMN_LETTER}:{EMAIL_COLUMN_LETTER}",
        ).execute()

        values = resp.get("values", [])
        for idx, row in enumerate(values, start=1):  # 1 tabanlı satır numarası
            cell = (row[0] if row else "").lower().strip()
            if cell == target:
                return idx
        return None
    except Exception as e:
        logger.warning(f"gsheets_sync: satır arama hatası ({sheet_name}/{email}): {e}")
        return None


def _append_row(service, spreadsheet_id: str, sheet_name: str, row: List[Any]) -> bool:
    """Sekmenin sonuna tek satır ekle. Başarı True, hata False."""
    try:
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range=f"'{sheet_name}'!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [row]},
        ).execute()
        return True
    except Exception as e:
        logger.warning(f"gsheets_sync: satır eklenemedi ({sheet_name}): {e}")
        return False


def _update_row(service, spreadsheet_id: str, sheet_name: str, row_number: int,
                row: List[Any]) -> bool:
    """Var olan satırı (1 tabanlı) yerinde güncelle. Başarı True, hata False."""
    try:
        service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"'{sheet_name}'!A{row_number}",
            valueInputOption="RAW",
            body={"values": [row]},
        ).execute()
        return True
    except Exception as e:
        logger.warning(f"gsheets_sync: satır güncellenemedi ({sheet_name}!{row_number}): {e}")
        return False


def _delete_row(service, spreadsheet_id: str, sheet_name: str, row_number: int) -> bool:
    """
    Satırı FİZİKSEL olarak sil (aşağıdaki satırlar yukarı kayar).
    deleteDimension 0 tabanlı yarı-açık aralık ister: 1 tabanlı N. satır → [N-1, N).
    """
    try:
        sheet_id = _get_sheet_id(service, spreadsheet_id, sheet_name)
        if sheet_id is None:
            return False

        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "requests": [
                    {
                        "deleteDimension": {
                            "range": {
                                "sheetId": sheet_id,
                                "dimension": "ROWS",
                                "startIndex": row_number - 1,
                                "endIndex": row_number,
                            }
                        }
                    }
                ]
            },
        ).execute()
        return True
    except Exception as e:
        logger.warning(f"gsheets_sync: satır silinemedi ({sheet_name}!{row_number}): {e}")
        return False


# ============================================================================
# Genel API — subs.py bunu background task olarak çağırır
# ============================================================================

def sync_subscriber_to_sheets(subscriber_id: int, event: str) -> None:
    """
    Tek aboneyi Google Sheets'e senkronla.

    event:
      "activated"     → Unsubscribed'dan çıkar (varsa), Subscribed'a ekle/güncelle
      "unsubscribed"  → Unsubscribed'a ekle, Subscribed'dan fiziksel olarak sil

    HİÇBİR ZAMAN exception fırlatmaz. Credential/spreadsheet_id/kütüphane yoksa sessizce döner.
    Retry YOK — kaçan senkron admin tam-export'u ile telafi edilir (§1.1).

    Kullanım (subs.py):
        background_tasks.add_task(sync_subscriber_to_sheets, subscriber_id, "activated")
    """
    try:
        if event not in ("activated", "unsubscribed"):
            logger.warning(f"gsheets_sync: bilinmeyen event '{event}', atlandı")
            return

        spreadsheet_id = _get_spreadsheet_id()
        if not spreadsheet_id:
            logger.debug("gsheets_sync: spreadsheet_id boş, senkron atlandı")
            return

        service = _get_sheets_service()
        if service is None:
            return

        from .exports import get_subscriber_for_export, sheet_row_for
        sub = get_subscriber_for_export(subscriber_id)
        if not sub:
            logger.warning(f"gsheets_sync: abone {subscriber_id} bulunamadı, senkron atlandı")
            return

        email = sub.get("email") or ""
        row = sheet_row_for(sub)

        if event == "activated":
            _sync_activated(service, spreadsheet_id, email, row)
        else:
            _sync_unsubscribed(service, spreadsheet_id, email, row)

    except Exception as e:
        # Dış hata asla confirm/unsubscribe akışını etkilemez (K6 / notify felsefesi)
        logger.warning(f"gsheets_sync error ({event}, id={subscriber_id}): {e}")


def _sync_activated(service, spreadsheet_id: str, email: str, row: List[Any]) -> None:
    """
    Aktivasyon geçişi. Çağrı sırası (veri kaybı riskini minimize eder):
      1) Subscribed sekmesini garanti et
      2) Subscribed'da satır varsa YERİNDE GÜNCELLE, yoksa APPEND   ⟵ önce yazma
      3) Unsubscribed'daki eski satırı sil (varsa)                  ⟵ sonra silme
    2 başarısız olursa 3 hiç denenmez → kayıt hiçbir sekmeden kaybolmaz.
    """
    _ensure_sheet(service, spreadsheet_id, SHEET_SUBSCRIBED)

    existing = _find_row_by_email(service, spreadsheet_id, SHEET_SUBSCRIBED, email)
    if existing and existing > 1:
        ok = _update_row(service, spreadsheet_id, SHEET_SUBSCRIBED, existing, row)
        action = "güncellendi"
    else:
        ok = _append_row(service, spreadsheet_id, SHEET_SUBSCRIBED, row)
        action = "eklendi"

    if not ok:
        logger.warning(f"gsheets_sync: activated yazımı başarısız ({email}), geçiş yarıda kesildi")
        return

    old = _find_row_by_email(service, spreadsheet_id, SHEET_UNSUBSCRIBED, email)
    if old and old > 1:
        _delete_row(service, spreadsheet_id, SHEET_UNSUBSCRIBED, old)

    logger.info(f"gsheets_sync: {email} → Subscribed ({action})")


def _sync_unsubscribed(service, spreadsheet_id: str, email: str, row: List[Any]) -> None:
    """
    Çıkış geçişi. Çağrı sırası — ÖNCE APPEND, SONRA deleteDimension:
      1) Unsubscribed sekmesini garanti et
      2) Unsubscribed'a APPEND (veya varsa yerinde güncelle)        ⟵ önce yazma
      3) Subscribed'daki satırı deleteDimension ile FİZİKSEL SİL    ⟵ sonra silme
    Ters sıra (önce sil) 2. adım başarısız olursa aboneyi tablodan tamamen yok ederdi.
    Bu sırada en kötü durum: kayıt geçici olarak iki sekmede birden görünür (tam export düzeltir).
    """
    _ensure_sheet(service, spreadsheet_id, SHEET_UNSUBSCRIBED)

    existing = _find_row_by_email(service, spreadsheet_id, SHEET_UNSUBSCRIBED, email)
    if existing and existing > 1:
        ok = _update_row(service, spreadsheet_id, SHEET_UNSUBSCRIBED, existing, row)
    else:
        ok = _append_row(service, spreadsheet_id, SHEET_UNSUBSCRIBED, row)

    if not ok:
        logger.warning(
            f"gsheets_sync: unsubscribed yazımı başarısız ({email}), "
            "Subscribed satırı KORUNDU (veri kaybı önlendi)"
        )
        return

    old = _find_row_by_email(service, spreadsheet_id, SHEET_SUBSCRIBED, email)
    if old and old > 1:
        _delete_row(service, spreadsheet_id, SHEET_SUBSCRIBED, old)

    logger.info(f"gsheets_sync: {email} → Unsubscribed (Subscribed'dan çıkarıldı)")
```

### §1.2.1 API çağrı sırası özeti (owner için tek bakışta)

| Olay | 1. adım | 2. adım | 3. adım | Kısmi hata sonucu |
|---|---|---|---|---|
| `activated` | `addSheet` (savunmacı) | `values.update` **veya** `values.append` → Subscribed | `batchUpdate/deleteDimension` → Unsubscribed'dan sil | En kötü: iki sekmede görünür |
| `unsubscribed` | `addSheet` (savunmacı) | `values.append` → Unsubscribed | `batchUpdate/deleteDimension` → Subscribed'dan sil | En kötü: iki sekmede görünür |

**Kural: her zaman ÖNCE hedefe yaz, SONRA kaynaktan sil.** Böylece hiçbir kısmi hata senaryosunda
abone kaydı tablodan tamamen kaybolmaz.

---

## §1.3 Değiştirilecek dosya: `api/app/routers/subs.py`

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/subs.py`

### §1.3.1 Import eklemesi (satır 8-12 bloğu)

```python
from ..db import db_session
from ..tokens import create_token, verify_token
from ..mailer import send_email
from ..config import get_settings
from ..gsheets_sync import sync_subscriber_to_sheets   # ⟵ YENİ (§1)
from .send import get_admin_settings
```

### §1.3.2 `confirm_subscription` — webhook çağrısından hemen sonra

Mevcut satır 220-224'ten **sonra**, `settings = get_settings()` satırından **önce** ekle:

```python
        # Webhook bildirimi (Dalga H — H2)
        _send_webhook_notification("subscriber.activated", {
            "subscriber_id": subscriber_id,
            "status": "active"
        })

        # Google Sheets gerçek zamanlı senkron (§1) — arka plan, hata dışa sızmaz
        background_tasks.add_task(sync_subscriber_to_sheets, subscriber_id, "activated")

        # Send welcome mail in background (F1)
        settings = get_settings()
```

`background_tasks: BackgroundTasks` parametresi **zaten mevcut** (satır 170) — imza değişmez.

### §1.3.3 `unsubscribe_post` — `background_tasks` parametresi EKLENİR

Mevcut (satır 292-316) yerine tam gövde:

```python
@router.post("/unsubscribe/{token}")
async def unsubscribe_post(token: str, background_tasks: BackgroundTasks):
    """
    POST unsubscribe: actually unsubscribe
    """
    result = verify_token(token, expected_purpose='unsubscribe')

    if not result:
        raise HTTPException(status_code=400, detail="Invalid token")

    subscriber_id = result['subscriber_id']

    try:
        with db_session() as conn:
            conn.execute(
                "UPDATE subscribers SET status = ?, unsubscribed_at = datetime('now'), updated_at = datetime('now') WHERE id = ?",
                ('unsubscribed', subscriber_id)
            )

        logger.info(f"Subscriber {subscriber_id} unsubscribed")

        # Webhook bildirimi (Dalga H — H2 deseniyle simetri)
        _send_webhook_notification("subscriber.unsubscribed", {
            "subscriber_id": subscriber_id,
            "status": "unsubscribed"
        })

        # Google Sheets gerçek zamanlı senkron (§1) — arka plan, hata dışa sızmaz
        background_tasks.add_task(sync_subscriber_to_sheets, subscriber_id, "unsubscribed")

        return {"status": "success", "message": "Başarıyla çıkış yaptınız"}

    except Exception as e:
        logger.exception(f"Unsubscribe error: {e}")
        raise HTTPException(status_code=500, detail="Error unsubscribing")
```

> **Not:** `subscriber.unsubscribed` webhook'u ek bir iyileştirmedir (Dalga H yalnız `activated`
> gönderiyordu). Webhook URL boşsa `_send_webhook_notification` erken döner — davranış değişmez.
> Owner istemiyorsa bu 4 satır atlanabilir, senkron bundan bağımsızdır.

### §1.3.4 `subscribe` — DEĞİŞİKLİK YOK (senkron açısından)

`POST /subscribe` **bilinçli olarak** Sheets'e yazmaz (§1.1 KVKK gerekçesi). §2.2.3 bu handler'ı
farklı bir nedenle (profil alanları) değiştirir.

---

## §1.4 Kabul kriterleri (§1)

Tüm komutlar `/opt/ki-ecosystem/apps/Ki_Daily/` dizininden çalıştırılır. Test aboneleri **gerçek**
olacak (`kibusiness.global@gmail.com` mevcut aktif abone — ona dokunmadan geçici bir test adresi
kullan) ve **test sonunda geri alınır**.

### K1.1 — Build ve modül import doğrulaması

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
docker compose up -d --build api
sleep 5
curl -s https://daily.kibusiness.co/app-api/health          # {"status":"ok",...}
docker compose exec -T api python -c "from app.gsheets_sync import sync_subscriber_to_sheets, _get_sheets_service; print('import OK', _get_sheets_service() is not None)"
# Beklenen: "import OK True"  (credential var, doğrulandı §0)
```

### K1.2 — Aktivasyon senkronu (gerçek abone, gerçek Sheets satırı)

```bash
# 1) Test adresiyle abone ol (pending) — Sheets'e HİÇBİR ŞEY yazılmamalı
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe \
  -H 'Content-Type: application/json' \
  -d '{"email":"kibusiness.global+synctest@gmail.com","first_name":"Sync","last_name":"Test"}'
# {"ok":true}

# 2) Sheets'te HENÜZ satır olmadığını doğrula (KVKK: pending yazılmaz)
docker compose exec -T api python -c "
from app.gsheets_sync import _get_sheets_service, _get_spreadsheet_id, _find_row_by_email
s=_get_sheets_service(); sid=_get_spreadsheet_id()
print('Subscribed satiri:', _find_row_by_email(s,sid,'Subscribed','kibusiness.global+synctest@gmail.com'))
"
# Beklenen: None

# 3) Confirm token'ını DB'den al ve onayla
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute(\"select id,email,status from subscribers where email like '%synctest%'\")))
"
# Onay linkini gelen e-postadan al (double opt-in) → tıkla veya:
curl -s -o /dev/null -w '%{http_code}\n' "https://daily.kibusiness.co/app-api/confirm/<CONFIRM_TOKEN>"   # 200

# 4) Arka plan görevi bitsin, sonra GERÇEK Sheets satırını doğrula
sleep 3
docker compose exec -T api python -c "
from app.gsheets_sync import _get_sheets_service, _get_spreadsheet_id, _find_row_by_email
s=_get_sheets_service(); sid=_get_spreadsheet_id()
r=_find_row_by_email(s,sid,'Subscribed','kibusiness.global+synctest@gmail.com')
print('Subscribed satir no:', r)
print(s.spreadsheets().values().get(spreadsheetId=sid, range=f\"'Subscribed'!A{r}:N{r}\").execute())
"
# Beklenen: satır no >= 2, satırda id/email/first_name/last_name/status='active' görünür

# 5) API loglarında senkron kaydı
docker compose logs --tail=40 api | grep gsheets_sync
# Beklenen: "gsheets_sync: kibusiness.global+synctest@gmail.com → Subscribed (eklendi)"
```

### K1.3 — Çıkış geçişi: satır Subscribed'dan silinip Unsubscribed'a taşınır

```bash
# 1) Unsubscribe token üret
docker compose exec -T api python -c "
import sys;sys.path.insert(0,'/app')
from app.tokens import create_token
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
sid=list(c.execute(\"select id from subscribers where email like '%synctest%'\"))[0][0]
print(create_token(purpose='unsubscribe', subscriber_id=sid))
"

# 2) POST unsubscribe
curl -s -X POST "https://daily.kibusiness.co/app-api/unsubscribe/<UNSUB_TOKEN>" -o /dev/null -w '%{http_code}\n'   # 200
sleep 3

# 3) GEÇİŞİ doğrula: Subscribed'da YOK, Unsubscribed'da VAR
docker compose exec -T api python -c "
from app.gsheets_sync import _get_sheets_service, _get_spreadsheet_id, _find_row_by_email
s=_get_sheets_service(); sid=_get_spreadsheet_id()
e='kibusiness.global+synctest@gmail.com'
print('Subscribed:', _find_row_by_email(s,sid,'Subscribed',e))       # None  ⟵ fiziksel silindi
print('Unsubscribed:', _find_row_by_email(s,sid,'Unsubscribed',e))   # >=2   ⟵ taşındı
"
docker compose logs --tail=20 api | grep gsheets_sync
# Beklenen: "→ Unsubscribed (Subscribed'dan çıkarıldı)"
```

### K1.4 — Hata toleransı: senkron çökse bile akış bozulmaz

```bash
# spreadsheet_id'yi geçici boşalt
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
c.execute(\"update admin_settings set value='' where key='gsheets_spreadsheet_id'\");c.commit()"

# unsubscribe hâlâ 200 dönmeli (senkron sessizce atlanır)
curl -s -X POST "https://daily.kibusiness.co/app-api/unsubscribe/<UNSUB_TOKEN>" -o /dev/null -w '%{http_code}\n'   # 200
docker compose logs --tail=20 api | grep "spreadsheet_id boş"

# GERİ AL — doğrulanmış gerçek değer
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
c.execute(\"update admin_settings set value='1WeApgRIyAkQ84zRknChgkz5SIpKGaJPauOkx8E1_6lc' where key='gsheets_spreadsheet_id'\");c.commit()
print(list(c.execute(\"select * from admin_settings where key='gsheets_spreadsheet_id'\")))"
```

### K1.5 — Mevcut tam-export bozulmadı (regresyon)

```bash
# Admin oturumu ile (mevcut /tmp/admin.txt cookie jar deseni, PLAN_KONSOLIDE §D)
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/integrations/gsheets/export
# Beklenen: {"exported":N,"subscribed":..,"unsubscribed":..,"updated_cells":..}
# Bu çağrı aynı zamanda §2'nin yeni header'ını Sheets'e MİGRE eder (§2.4/K2.6).
```

### K1.6 — GERİ ALMA (test aboneliğini temizle)

```bash
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');c.execute('PRAGMA foreign_keys=ON')
c.execute(\"delete from subscribers where email like '%synctest%'\");c.commit()
print(list(c.execute('select id,email,status from subscribers')))"
# Beklenen: yalnız 2 gerçek abone (6, 13)

# Sheets'teki test satırını da temizle: tam export'u tekrar çalıştır (K1.5) —
# clear+update yaptığı için silinmiş aboneye ait satır kalmaz.
```

---

## §1.5 Riskler / owner kararı gereken noktalar (§1)

| # | Risk / karar | Etki | Öneri |
|---|---|---|---|
| R1.1 | **Google'a kişisel veri akışı gerçek zamanlı hale geliyor.** Artık isim/soyisim/telefon/adres da (§2) Sheets'e yazılacak. | KVKK: veri işleyen (Google) ve aktarım kapsamı genişliyor | Gizlilik politikasına "abone verileri Google Sheets üzerinde tutulur" cümlesi eklenmeli. **Owner kararı.** |
| R1.2 | Rate limit: Sheets API kotası (varsayılan 60 okuma + 60 yazma / dakika / kullanıcı). Her senkron 2-4 çağrı yapar. | Kitlesel onay dalgasında (>15 confirm/dk) senkron kaybı | Kabul edilebilir — kayıp tam-export ile telafi edilir. Retry eklemek K6'yı ihlal eder. |
| R1.3 | `_find_row_by_email` her seferinde tüm B kolonunu okur. | 10.000+ abonede senkron başına ~200KB transfer | Mevcut ölçekte (2 abone) önemsiz. >2.000 abonede `values.get` yerine Sheets `developerMetadata` veya satır index cache'i düşünülür — **şimdilik kapsam dışı**. |
| R1.4 | Sheets'e elle müdahale (owner satır ekler/siler) senkronu bozabilir. | Yanlış satır silinmesi teorik olarak mümkün (e-posta eşleşmesiyle çalıştığı için pratikte düşük) | `_delete_row` yalnız `row > 1` şartıyla çalışır (header korunur). Owner'a "Sheets'i elle düzenlemeyin, kaynak SQLite'tır" notu verilmeli. |
| R1.5 | `subscriber.unsubscribed` webhook'u yeni bir olay tipi. | n8n/dış tüketiciler bu olayı tanımıyorsa yoksayar | Zararsız; owner istemezse §1.3.3'teki 4 satır çıkarılabilir. |

---

# §2 — Yeni Profil Alanları (isim, soyisim, telefon, adres)

## §2.1 Kapsam

**Amaç:** `subscribers` tablosuna `first_name`, `last_name`, `phone`, `address` alanları eklenir;
abonelik formunda toplanır, hesap sayfasından güncellenebilir, tüm dışa aktarımlarda (CSV, xlsx,
Notion, Google Sheets — hem manuel hem §1 senkronu) görünür.

**Zorunluluk modeli (kritik karar):**
- **DB seviyesinde hiçbir NOT NULL / CHECK YOK.** SQLite'ta `ALTER TABLE ... ADD COLUMN` ile
  `NOT NULL` (varsayılansız) eklenemez ve mevcut 2 gerçek abonenin (`id 6`, `id 13`) satırları
  bozulur. Kolonlar saf `TEXT` (nullable) olarak eklenir.
- **Zorunluluk YALNIZCA API/Pydantic seviyesinde:** yeni `POST /subscribe` istekleri
  `first_name` + `last_name` olmadan **422** döner. `phone`/`address` opsiyoneldir.
- Mevcut 2 abone DB'de `NULL` isim/soyisim ile kalır, hiçbir sorgu/export hata vermez
  (`COALESCE(..., '')` kullanılır).

**Kapsam DIŞI:**
- Mevcut abonelere retroaktif isim zorlaması yok (giriş engellenmez, uyarı gösterilmez).
- Adres için yapılandırılmış alanlar (il/ilçe/posta kodu) yok — tek `address TEXT` serbest metin.
- Telefon doğrulama (SMS OTP) yok.

---

## §2.2 Oluşturulacak / değiştirilecek dosyalar

### §2.2.1 `api/app/exports.py` — paylaşılan satır formatı (ÖN KOŞUL, İLK UYGULA)

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/exports.py`

Bu dosya §1 ve §2'nin ortak temelidir: `SHEET_HEADER` + `sheet_row_for()` tek kaynak olur, böylece
manuel tam export ve gerçek zamanlı senkron **aynı** satır formatını üretir (Fable raporu şartı).

**TAM YENİ İÇERİK:**

```python
"""
Abone verisini dışa aktarma (CSV, xlsx, Google Sheets)
Dalga H — H1/H5/H6
§2 (PLAN_SYNC_VE_PROFIL.md): first_name/last_name/phone/address alanları eklendi;
   SHEET_HEADER + sheet_row_for() paylaşılan satır formatı olarak buraya taşındı.
"""
import logging
from typing import List, Dict, Optional, Any
from .db import db_session

logger = logging.getLogger(__name__)

# Tüm dışa aktarımların (CSV / xlsx / Notion / Sheets) tek kanonik kolon sırası.
# DİKKAT: email İKİNCİ kolonda (B) olmak ZORUNDA —
# gsheets_sync._find_row_by_email 'B:B' aralığını tarar (§1.2).
EXPORT_COLUMNS = [
    'id', 'email', 'first_name', 'last_name', 'phone', 'address',
    'status', 'consent_text_version', 'personalize', 'digest_mode',
    'confirmed_at', 'unsubscribed_at', 'reminder_sent_at', 'created_at',
]

# Google Sheets header satırı = EXPORT_COLUMNS ile birebir aynı sıra.
SHEET_HEADER = list(EXPORT_COLUMNS)

_SELECT_SQL = """
    SELECT
        id,
        email,
        COALESCE(first_name, '') as first_name,
        COALESCE(last_name, '')  as last_name,
        COALESCE(phone, '')      as phone,
        COALESCE(address, '')    as address,
        status,
        consent_text_version,
        COALESCE(personalize, 0) as personalize,
        COALESCE(digest_mode, 'full') as digest_mode,
        confirmed_at,
        unsubscribed_at,
        reminder_sent_at,
        created_at
    FROM subscribers
"""


def get_subscribers_for_export() -> List[Dict]:
    """
    Dışa aktarma için TÜM abone listesini döndür.
    Kolonlar: EXPORT_COLUMNS (§2.2.1)

    H1 (CSV), H5 (xlsx) ve H6 (Sheets tam export) aynı fonksiyonu kullanır.
    """
    try:
        with db_session() as conn:
            rows = conn.execute(_SELECT_SQL + " ORDER BY id").fetchall()
            return [dict(row) for row in rows]
    except Exception as e:
        logger.exception(f"Error fetching subscribers for export: {e}")
        return []


def get_subscriber_for_export(subscriber_id: int) -> Optional[Dict]:
    """
    TEK aboneyi dışa aktarma formatında döndür (§1 gerçek zamanlı senkron için).
    Bulunamazsa veya hata olursa None.
    """
    try:
        with db_session() as conn:
            row = conn.execute(
                _SELECT_SQL + " WHERE id = ?", (subscriber_id,)
            ).fetchone()
            return dict(row) if row else None
    except Exception as e:
        logger.exception(f"Error fetching subscriber {subscriber_id} for export: {e}")
        return None


def sheet_row_for(sub: Dict) -> List[Any]:
    """
    Bir abone sözlüğünü Google Sheets satırına çevir (SHEET_HEADER sırasıyla).
    Serbest metin alanlarına CSV/formül enjeksiyonu savunması uygulanır —
    Sheets hücreleri de '=' ile başlayan değerleri formül olarak yorumlar.

    integrations.py:export_to_gsheets (manuel tam export) ve
    gsheets_sync.sync_subscriber_to_sheets (gerçek zamanlı) AYNI bu fonksiyonu kullanır.
    """
    free_text = {'email', 'first_name', 'last_name', 'phone', 'address'}
    row = []
    for col in SHEET_HEADER:
        value = sub.get(col)
        if col in free_text and isinstance(value, str):
            value = escape_csv_cell(value)
        row.append(value)
    return row


def escape_csv_cell(value: str) -> str:
    """
    CSV / Sheets formül enjeksiyonu savunması.
    Hücre =, +, -, @ ile başlıyorsa başına ' koy.
    """
    if not value:
        return value

    value_str = str(value).strip()
    if value_str and value_str[0] in ('=', '+', '-', '@'):
        return "'" + value_str
    return value_str
```

> **Not:** `escape_csv_cell` gövdesi ve davranışı **aynen korundu** (mevcut çağıranlar bozulmaz);
> yalnızca dosya sonuna taşındı ve yeni serbest-metin alanlar `sheet_row_for` içinde ona bağlandı.

### §2.2.2 `api/app/db.py` — 4 yeni kolon (`_ensure_column` deseni)

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/db.py`

`init_db()` içinde, mevcut Dalga F satırlarından (satır 84-86) **sonra**, `conn.commit()`'ten
**önce** ekle:

```python
        # Dalga F: Üyelik hatırlatması ve özet mod kolonları (idempotent)
        _ensure_column(conn, 'subscribers', 'reminder_sent_at', 'reminder_sent_at TEXT')
        _ensure_column(conn, 'subscribers', 'digest_mode', "digest_mode TEXT DEFAULT 'full'")

        # §2 (PLAN_SYNC_VE_PROFIL.md): Profil alanları (idempotent).
        # NOT NULL/CHECK YOK — SQLite ALTER TABLE ile eklenemez ve mevcut aboneleri bozar.
        # Zorunluluk API/Pydantic seviyesinde uygulanır (§2.2.3).
        _ensure_column(conn, 'subscribers', 'first_name', 'first_name TEXT')
        _ensure_column(conn, 'subscribers', 'last_name',  'last_name TEXT')
        _ensure_column(conn, 'subscribers', 'phone',      'phone TEXT')
        _ensure_column(conn, 'subscribers', 'address',    'address TEXT')

        conn.commit()
```

`api/schema.sql`'in `CREATE TABLE subscribers` bloğu **DEĞİŞTİRİLMEZ** —
PLAN_KONSOLIDE_5_DALGA.md §25.4 kuralı: "`subscribers` tablosunun DDL'i hiçbir dalgada yeniden
yaratılmaz". Yeni kolonlar `_ensure_column` ile eklenenler listesine katılır
(`personalize`, `is_admin`, `reminder_sent_at`, `digest_mode` + **`first_name`, `last_name`,
`phone`, `address`**).

Ancak izlenebilirlik için `schema.sql`'in sonuna **yorum** eklenir:

```sql
-- §2 (PLAN_SYNC_VE_PROFIL.md) — subscribers profil kolonları db.py:_ensure_column ile eklenir:
--   first_name TEXT, last_name TEXT, phone TEXT, address TEXT
-- (SQLite ALTER TABLE NOT NULL desteklemediği için bu tabloya DDL olarak yazılmaz)
```

### §2.2.3 `api/app/routers/subs.py` — `SubscribeRequest` + INSERT

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/subs.py`

**(a) Import satırı (satır 4):**

```python
from pydantic import BaseModel, EmailStr, Field, field_validator
```

**(b) `SubscribeRequest` (satır 58-60) yerine:**

```python
# §2: consent metni yeni veri kapsamını (isim/soyisim/telefon/adres) içerdiği için
# YENİ abonelerde consent sürümü v2'ye çıkarılır. Mevcut v1 / legacy-n8n
# abonelere RETROAKTİF UYGULANMAZ (§2.5/R2.4).
CONSENT_TEXT_VERSION = 'v2'

# Serbest metin alanları için üst sınırlar (DB'de CHECK yok — §2.1)
MAX_NAME_LEN = 80
MAX_PHONE_LEN = 32
MAX_ADDRESS_LEN = 500


class SubscribeRequest(BaseModel):
    email: str
    first_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    last_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    phone: Optional[str] = Field(None, max_length=MAX_PHONE_LEN)
    address: Optional[str] = Field(None, max_length=MAX_ADDRESS_LEN)
    ref: Optional[str] = None  # Referral nonce (Dalga G)

    @field_validator('first_name', 'last_name')
    @classmethod
    def _strip_required(cls, v: str) -> str:
        v = (v or '').strip()
        if not v:
            raise ValueError('boş olamaz')
        return v

    @field_validator('phone', 'address')
    @classmethod
    def _strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None
```

`typing.Optional` importu gerekir (dosya başına `from typing import Optional`).

**(c) Yeni abone INSERT'i (satır 100-105) yerine:**

```python
            else:
                # Create new subscriber (§2: profil alanları)
                cursor = conn.execute(
                    """INSERT INTO subscribers
                           (email, status, consent_text_version,
                            first_name, last_name, phone, address)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (email, 'pending', CONSENT_TEXT_VERSION,
                     req.first_name, req.last_name, req.phone, req.address)
                )
                subscriber_id = cursor.lastrowid
```

**(d) Yeniden aktivasyon dalı (satır 90-96) — profil alanları da tazelenir:**

```python
                elif existing['status'] == 'unsubscribed':
                    # Reactivate (§2: form yeniden dolduruldu, profili tazele)
                    conn.execute(
                        """UPDATE subscribers
                              SET status = ?,
                                  first_name = ?,
                                  last_name = ?,
                                  phone = COALESCE(?, phone),
                                  address = COALESCE(?, address),
                                  consent_text_version = ?,
                                  updated_at = datetime('now')
                            WHERE id = ?""",
                        ('pending', req.first_name, req.last_name,
                         req.phone, req.address, CONSENT_TEXT_VERSION, existing['id'])
                    )
                    subscriber_id = existing['id']
```

`phone`/`address` için `COALESCE(?, phone)` kullanılması, kullanıcı bu opsiyonel alanları bu kez boş
bıraktıysa **eski değerin silinmemesini** sağlar.

**(e) Onay e-postasında hitap (opsiyonel iyileştirme):** satır 136'daki
`<h2>Newsletter Aboneliğini Onayla</h2>` →
`<h2>{req.first_name}, Newsletter Aboneliğini Onayla</h2>`.
`req.first_name` Pydantic tarafından doğrulanmış ve strip edilmiştir; yine de HTML enjeksiyonuna
karşı kaçış gerekir:

```python
            import html as _html
            greeting_name = _html.escape(req.first_name)
```

ve şablonda `{greeting_name}` kullanılır. **Bu adım atlanabilir** — atlanırsa e-posta gövdesi
aynen kalır.

### §2.2.4 `api/app/routers/me.py` — `/me` yanıtı + YENİ `PUT /me/profile`

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/me.py`

**(a) `get_me` SELECT'i (satır 70-73) yerine:**

```python
            # Subscriber bilgileri (§2: profil alanları)
            subscriber = conn.execute(
                """SELECT id, email, status, created_at, personalize, digest_mode,
                          first_name, last_name, phone, address
                     FROM subscribers WHERE id = ?""",
                (subscriber_id,)
            ).fetchone()
```

**(b) `get_me` yanıt dict'ine (satır 84-90 bloğuna) ekle:**

```python
            return {
                "id": subscriber['id'],
                "email": subscriber['email'],
                "status": subscriber['status'],
                # §2: profil alanları — mevcut abonelerde NULL olabilir, '' olarak döner
                "first_name": subscriber['first_name'] or '',
                "last_name": subscriber['last_name'] or '',
                "phone": subscriber['phone'] or '',
                "address": subscriber['address'] or '',
                "personalize": bool(subscriber['personalize'] if subscriber['personalize'] else False),
                "digest_mode": subscriber['digest_mode'] or 'full',  # F3: default to 'full'
                "created_at": subscriber['created_at'],
                "preferences": [
                    ...  # DEĞİŞMEDİ
                ]
            }
```

**(c) `/me/export` — DOĞRULANDI, KOD DEĞİŞİKLİĞİ GEREKMİYOR.**
`me.py:211-214` `SELECT * FROM subscribers` kullanıyor ve satır 256'da `dict(subscriber)` ile
serileştiriyor. `_ensure_column` ile eklenen 4 kolon `SELECT *` sonucuna otomatik girer.
**Yine de K2.4 kabul kriteri bunu gerçek çağrıyla doğrular** (Fable'ın "DOĞRULA" notu karşılandı).

**(d) YENİ endpoint `PUT /me/profile`** — mevcut abonelerin (ve `hesap.html` formunun) profilini
güncellemesi için. `update_preferences`'ın (satır 109) hemen **öncesine** eklenir. Yeni Pydantic
modeli satır 32'den sonra tanımlanır:

```python
# §2: Profil güncelleme
MAX_NAME_LEN = 80
MAX_PHONE_LEN = 32
MAX_ADDRESS_LEN = 500


class MeProfileRequest(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    last_name: str = Field(..., min_length=1, max_length=MAX_NAME_LEN)
    phone: Optional[str] = Field(None, max_length=MAX_PHONE_LEN)
    address: Optional[str] = Field(None, max_length=MAX_ADDRESS_LEN)
```

(`from pydantic import BaseModel, Field` — satır 9'daki import genişletilir.)

```python
@router.put("/me/profile")
async def update_profile(
    req: MeProfileRequest,
    kid_sess: Optional[str] = Cookie(None)
):
    """
    Profil alanlarını güncelle (§2 — isim, soyisim, telefon, adres).
    Oturum gerekli. E-posta BU ENDPOINT'TEN DEĞİŞTİRİLEMEZ
    (e-posta değişimi yeni bir double opt-in akışı gerektirir — kapsam dışı).
    """
    subscriber_id = get_session_subscriber_id(kid_sess)
    if not subscriber_id:
        raise HTTPException(status_code=401, detail="Oturum gerekli")

    first_name = req.first_name.strip()
    last_name = req.last_name.strip()
    if not first_name or not last_name:
        raise HTTPException(status_code=400, detail="İsim ve soyisim zorunludur")

    phone = (req.phone or '').strip() or None
    address = (req.address or '').strip() or None

    try:
        with db_session() as conn:
            result = conn.execute(
                """UPDATE subscribers
                      SET first_name = ?,
                          last_name = ?,
                          phone = ?,
                          address = ?,
                          updated_at = datetime('now')
                    WHERE id = ?""",
                (first_name, last_name, phone, address, subscriber_id)
            )

            if result.rowcount == 0:
                raise HTTPException(status_code=404, detail="Abone bulunamadı")

        logger.info(f"Profile updated for subscriber {subscriber_id}")
        return {"ok": True}

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error updating profile: {e}")
        raise HTTPException(status_code=500, detail="Profil güncelleme hatası")
```

> **Neden bu endpoint Fable raporunda yoktu ama gerekli:** Fable "`hesap.html`'e yeni alanlar için
> input eklenir" dedi; input'ların bir kaydetme hedefi olmalı. `PUT /me/preferences`'a
> bindirmek yerine ayrı endpoint tercih edildi — tercih güncellemesi (tercihleri silip yeniden
> yazan, hassas bir işlem) ile profil güncellemesi bağımsız kalır ve `PUT /me/preferences`'ın
> mevcut sözleşmesi bozulmaz.
>
> **Bu endpoint aynı zamanda §2'nin geriye dönük telafi yoludur:** mevcut 2 abone (`id 6`, `id 13`)
> giriş yapıp isimlerini kendileri doldurabilir. Zorunlu tutulmaz.

### §2.2.5 `api/app/routers/admin_dashboard.py` — CSV / xlsx kolon listeleri

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/admin_dashboard.py`

İki yerde elle yazılmış kolon listesi var; ikisi de paylaşılan sabite bağlanır.

**(a) Import (satır 19):**

```python
from ..exports import get_subscribers_for_export, escape_csv_cell, EXPORT_COLUMNS
```

**(b) `export_subscribers_csv` — satır 865-871 yerine:**

```python
        writer = csv.DictWriter(output, fieldnames=EXPORT_COLUMNS)
```

Satır 877-885'teki enjeksiyon kaçış döngüsü **değişmeden** çalışır — `sub.items()` üzerinde
gezindiği için yeni alanlara (`first_name`, `last_name`, `phone`, `address`) `escape_csv_cell`
otomatik uygulanır (hepsi `str`).

**(c) `export_subscribers_xlsx` — satır 937-941 yerine:**

```python
        headers = list(EXPORT_COLUMNS)
        ws.append(headers)
```

ve satır 947 sonrasındaki elle yazılmış `row = [sub.get('id'), ...]` listesi yerine:

```python
        for sub in subscribers:
            ws.append([sub.get(col) for col in EXPORT_COLUMNS])
```

**(d) Abone listesi tablosu — YOK, dolayısıyla yapılacak iş yok.**
Doğrulandı: `admin_dashboard.py` yalnız agregat sayaçlar ve `send_jobs` / `engagement_events`
tabloları gösteriyor; abone bazlı satır listesi UI'da hiç yok. Fable'ın "admin dashboard abone
listesine isim/soyisim ekle (opsiyonel)" maddesi **yeni bir tablo yazmak** anlamına gelirdi.
**Karar: kapsam dışı.** Owner isterse ayrı bir iş olarak açılır — abone bazlı veri hâlihazırda
CSV/xlsx/Sheets üzerinden erişilebilir.

### §2.2.6 `api/app/routers/integrations.py` — Notion + Sheets tam export

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/api/app/routers/integrations.py`

**(a) Notion export — SELECT (satır 87-91) yerine:**

```python
            subscribers = conn.execute("""
                SELECT id, email, status, created_at, confirmed_at,
                       COALESCE(first_name, '') as first_name,
                       COALESCE(last_name, '')  as last_name,
                       COALESCE(phone, '')      as phone,
                       COALESCE(address, '')    as address
                FROM subscribers
                ORDER BY id
            """).fetchall()
```

**(b) Notion `page_data.properties` (satır 100-108) yerine:**

```python
                page_data = {
                    "parent": {"database_id": database_id},
                    "properties": {
                        "Email": {"title": [{"text": {"content": sub['email']}}]},
                        "Status": {"select": {"name": sub['status']}},
                        "Subscriber ID": {"number": sub['id']},
                        "Created At": {"date": {"start": sub['created_at'][:10]}},
                        # §2: profil alanları
                        "First Name": {"rich_text": [{"text": {"content": sub['first_name']}}]},
                        "Last Name": {"rich_text": [{"text": {"content": sub['last_name']}}]},
                        "Phone": {"phone_number": sub['phone'] or None},
                        "Address": {"rich_text": [{"text": {"content": sub['address']}}]},
                    }
                }
```

> **Notion şema ön koşulu:** Notion database'inde "First Name" (rich_text), "Last Name"
> (rich_text), "Phone" (phone_number), "Address" (rich_text) property'leri **elle
> oluşturulmalıdır**; yoksa Notion API 400 döner. Mevcut kod bu durumu satır 121-126'da
> `failed += 1` + `logger.warning` ile yakalar — export çökmez, sadece o satır atlanır.
> **Owner adımı** (K2.5'te doğrulanır).

**(c) Google Sheets tam export (satır 251-263) yerine — paylaşılan formata bağlanır:**

```python
        # Abone listesini oku
        from ..exports import get_subscribers_for_export, SHEET_HEADER, sheet_row_for
        subscribers = get_subscribers_for_export()

        header = list(SHEET_HEADER)

        def row_for(sub):
            return sheet_row_for(sub)
```

Satır 265-306 (sekme ayrımı, `clear` + `update`, dönüş gövdesi) **değişmez.** Böylece manuel tam
export ve §1 gerçek zamanlı senkronu **birebir aynı** satır formatını üretir (Fable şartı).

**(d) `range=f"'{sheet_name}'!A:Z"` — DEĞİŞİKLİK GEREKMİYOR.**
Yeni kolon sayısı 14 (A..N) < 26 (Z). Kolon sayısı 26'yı geçerse bu aralık `A:AZ` yapılmalıdır —
şimdilik güvenli, kod yorumuna not düşülür.

### §2.2.7 `generator/templates/base.html` — abone formu

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/generator/templates/base.html`

Bu şablon `dist/` altındaki tüm sayfaları üretir. Değişiklik sonrası **generator build
çalıştırılmalıdır** (K2.7).

**(a) CSS — satır 175-176 (`.subscribe form{display:flex;...}`) yerine:**
Form artık tek satır değil, dikey yığın olduğu için:

```css
  .subscribe form{display:flex;flex-direction:column;gap:8px}
  .subscribe .name-row{display:flex;gap:8px}
  .subscribe .name-row input{flex:1;min-width:0}
  .subscribe input[type=email],
  .subscribe input[type=text],
  .subscribe input[type=tel]{width:100%;padding:10px;border:1px solid var(--rule);
    background:var(--paper);font-family:inherit;font-size:14px;box-sizing:border-box}
  .subscribe details{font-size:13px;color:var(--muted)}
  .subscribe details summary{cursor:pointer;padding:4px 0}
  .subscribe details .opt-fields{display:flex;flex-direction:column;gap:8px;margin-top:8px}
```

(Mevcut `.subscribe input[type=email]{flex:1;...}` kuralı yukarıdakiyle **değiştirilir**;
`.subscribe button` kuralı satır 178-181 **korunur**, yalnız `align-self:flex-start` eklenebilir.)

**(b) Form gövdesi — satır 278-281 yerine (ÖNERİLEN UX: kademeli açılım, §2.5/R2.1):**

```html
      <form id="ki-daily-subscribe-form">
        <div class="name-row">
          <input type="text" name="first_name" placeholder="Adın" required maxlength="80" autocomplete="given-name">
          <input type="text" name="last_name" placeholder="Soyadın" required maxlength="80" autocomplete="family-name">
        </div>
        <input type="email" name="email" placeholder="eposta@adresin.com" required autocomplete="email">
        <details>
          <summary>İsteğe bağlı: telefon ve adres</summary>
          <div class="opt-fields">
            <input type="tel" name="phone" placeholder="Telefon (isteğe bağlı)" maxlength="32" autocomplete="tel">
            <input type="text" name="address" placeholder="Adres (isteğe bağlı)" maxlength="500" autocomplete="street-address">
          </div>
        </details>
        <button type="submit">Abone Ol</button>
      </form>
```

**(c) Rıza metni — satır 285 yerine (yeni veri kapsamı, `consent_text_version='v2'` ile tutarlı):**

```html
          <span>Bültene abone olmak için ad, soyad ve e-posta adresim (ile verdiysem telefon ve
          adresim) saklanmasına ve bana haber gönderilmesine izin veriyorum. Bkz.
          <a href="/privacy" style="color:inherit">gizlilik politikası</a>.</span>
```

**(d) JS — satır 337-342 yerine:**

```javascript
    var first = form.first_name.value.trim();
    var last  = form.last_name.value.trim();
    var email = form.email.value.trim();
    if (!first || !last) {
      msg.textContent = 'Ad ve soyad zorunludur.';
      return;
    }
    msg.textContent = 'Gönderiliyor…';
    // Referral tracking (Dalga G)
    var ref = new URLSearchParams(location.search).get('ref');
    var body = {email: email, first_name: first, last_name: last};
    var phone = form.phone ? form.phone.value.trim() : '';
    var address = form.address ? form.address.value.trim() : '';
    if (phone) body.phone = phone;
    if (address) body.address = address;
    if (ref) body.ref = ref;
```

Satır 343-357 (`fetch` + mesajlar) **değişmez.** `r.ok` kontrolü 422'yi otomatik yakalar
("Bir şeyler ters gitti" mesajı gösterilir).

### §2.2.8 `dist/hesap.html` — profil kartı

**TAM YOL:** `/opt/ki-ecosystem/apps/Ki_Daily/dist/hesap.html`

Bu dosya **elle yazılmıştır** (PLAN_KONSOLIDE_5_DALGA.md §25.5/O6 — generator kaynağı yok,
`_promote()` dosya bazında çalıştığı için build silmez). Doğrudan düzenlenir.

**(a) "Hesap Bilgileri" kartı (satır 92-100) yerine — profil formu eklenir:**

```html
    <div class="card">
      <h2>Hesap Bilgileri</h2>
      <p><strong>E-Posta:</strong> <span id="account-email"></span></p>
      <p><strong>Abone Durumu:</strong> <span id="account-status"></span></p>

      <h3 style="margin-top:24px">Profil</h3>
      <div id="profile-msg" class="msg" style="display:none"></div>
      <div class="form-group">
        <label for="profile-first-name">Ad *</label>
        <input type="text" id="profile-first-name" maxlength="80" autocomplete="given-name" required>
      </div>
      <div class="form-group">
        <label for="profile-last-name">Soyad *</label>
        <input type="text" id="profile-last-name" maxlength="80" autocomplete="family-name" required>
      </div>
      <div class="form-group">
        <label for="profile-phone">Telefon (isteğe bağlı)</label>
        <input type="tel" id="profile-phone" maxlength="32" autocomplete="tel">
      </div>
      <div class="form-group">
        <label for="profile-address">Adres (isteğe bağlı)</label>
        <textarea id="profile-address" rows="3" maxlength="500" autocomplete="street-address"></textarea>
      </div>
      <button type="button" id="btn-save-profile">Profili Kaydet</button>

      <div style="margin-top:20px">
        <button type="button" id="btn-logout">Çıkış Yap</button>
        <button type="button" id="btn-delete" style="margin-left:10px;background:#dc3545">Hesabı Sil</button>
      </div>
    </div>
```

(Not: mevcut "Hesapı Sil" yazım hatası da düzeltildi → "Hesabı Sil".)

**(b) JS — `/me` yanıtını forma doldur.** Mevcut `renderAccount`/`me` işleyicisi (satır ~180-246
arası, `fetch('.../app-api/me')` sonrası) içine ekle:

```javascript
    // §2: profil alanlarını doldur
    var pf = document.getElementById('profile-first-name');
    var pl = document.getElementById('profile-last-name');
    var pp = document.getElementById('profile-phone');
    var pa = document.getElementById('profile-address');
    if (pf) pf.value = data.first_name || '';
    if (pl) pl.value = data.last_name || '';
    if (pp) pp.value = data.phone || '';
    if (pa) pa.value = data.address || '';
```

**(c) JS — kaydetme işleyicisi.** Mevcut `btn-save-prefs` işleyicisinin (satır ~355 civarı)
yanına ekle:

```javascript
  var btnSaveProfile = document.getElementById('btn-save-profile');
  var profileMsg = document.getElementById('profile-msg');
  if (btnSaveProfile) {
    btnSaveProfile.addEventListener('click', function(){
      var first = document.getElementById('profile-first-name').value.trim();
      var last  = document.getElementById('profile-last-name').value.trim();
      var phone = document.getElementById('profile-phone').value.trim();
      var address = document.getElementById('profile-address').value.trim();

      function show(text, isError){
        profileMsg.textContent = text;
        profileMsg.style.display = 'block';
        profileMsg.style.color = isError ? '#dc3545' : 'inherit';
      }

      if (!first || !last) { show('Ad ve soyad zorunludur.', true); return; }

      show('Kaydediliyor…', false);
      fetch('https://daily.kibusiness.co/app-api/me/profile', {
        method: 'PUT',
        credentials: 'include',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          first_name: first,
          last_name: last,
          phone: phone || null,
          address: address || null
        })
      }).then(function(r){
        if (r.ok) { show('Profil kaydedildi.', false); }
        else { show('Kaydedilemedi (' + r.status + ').', true); }
      }).catch(function(){
        show('Bağlantı hatası.', true);
      });
    });
  }
```

`textarea` için CSS: mevcut satır 42 kuralı (`input, select, textarea{...}`) `textarea`'yı zaten
kapsıyor — ek CSS gerekmez.

---

## §2.3 Dağıtım sırası (KRİTİK — sıra hatası canlı aboneliği kırar)

`SubscribeRequest` `first_name`/`last_name`'i **zorunlu** yaptığı için, API yeni koda geçtiği andan
itibaren **eski `dist/` HTML'i (yalnız `email` gönderen) 422 alır.** Bu yüzden API ve statik site
**tek pencerede** dağıtılır:

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily

# 1) Statik siteyi ÖNCE üret (nginx dist'i read-only mount ediyor, anında yayına girer)
python3 generator/build.py          # base.html → dist/*.html
#    (hesap.html elle düzenlendi, build onu silmez — O6 doğrulandı)

# 2) API'yi hemen ardından yeniden build et
docker compose up -d --build api
sleep 5
curl -s https://daily.kibusiness.co/app-api/health
```

**Kesinti penceresi:** 1 ve 2 arasında yeni HTML zorunlu alanları gönderir, eski API onları
yoksayar → abonelik **çalışmaya devam eder** (yalnız isim kaydedilmez). Ters sıra (önce API) ise
o pencerede tüm abonelikleri 422'ye düşürürdü. **Bu yüzden sıra: HTML → API.**

---

## §2.4 Kabul kriterleri (§2)

### K2.1 — Şema ve mevcut aboneler bozulmadı

```bash
cd /opt/ki-ecosystem/apps/Ki_Daily
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print([r[1] for r in c.execute('PRAGMA table_info(subscribers)')])
print(list(c.execute('select id,email,status,first_name,last_name,phone,address from subscribers')))
"
# Beklenen kolonlar: ...,personalize,reminder_sent_at,digest_mode,first_name,last_name,phone,address
# Beklenen satırlar: (6,'kibusiness.global@gmail.com','active',None,None,None,None)
#                    (13,'aysegulyvs@icloud.com','active',None,None,None,None)
#   ⟵ NULL, hata YOK (§2.1 kararı doğrulandı)

# init_db idempotent mi? (ikinci kez çağır, hata olmamalı)
docker compose restart api && sleep 5
docker compose logs --tail=20 api | grep -Ei "Added column|Database schema initialized"
```

### K2.2 — Zorunluluk API seviyesinde çalışıyor (422)

```bash
# İsim YOK → 422
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/subscribe \
  -H 'Content-Type: application/json' -d '{"email":"kibusiness.global+p1@gmail.com"}'
# Beklenen: 422

# Boş/whitespace isim → 422
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://daily.kibusiness.co/app-api/subscribe \
  -H 'Content-Type: application/json' \
  -d '{"email":"kibusiness.global+p2@gmail.com","first_name":"   ","last_name":"Yılmaz"}'
# Beklenen: 422

# Tam kayıt → 200 ve DB'de alanlar dolu
curl -s -X POST https://daily.kibusiness.co/app-api/subscribe \
  -H 'Content-Type: application/json' \
  -d '{"email":"kibusiness.global+p3@gmail.com","first_name":"Ayşe","last_name":"Öztürk","phone":"+90 555 111 22 33","address":"Kadıköy, İstanbul"}'
# {"ok":true}
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
print(list(c.execute(\"select id,email,first_name,last_name,phone,address,consent_text_version from subscribers where email like '%+p3%'\")))"
# Beklenen: (...,'Ayşe','Öztürk','+90 555 111 22 33','Kadıköy, İstanbul','v2')
#   ⟵ Türkçe karakterler bozulmamış, consent v2
```

### K2.3 — `PUT /me/profile` (gerçek oturumla)

```bash
# Magic-link oturumu aç (PLAN_KONSOLIDE §C deseni)
curl -s -X POST https://daily.kibusiness.co/app-api/auth/login \
  -H 'Content-Type: application/json' -d '{"email":"kibusiness.global@gmail.com"}'
# gelen linkten token al:
curl -s -c /tmp/c.txt "https://daily.kibusiness.co/app-api/auth/callback/<TOKEN>" -o /dev/null -w '%{http_code}\n'  # 302

# Oturumsuz → 401
curl -s -o /dev/null -w '%{http_code}\n' -X PUT https://daily.kibusiness.co/app-api/me/profile \
  -H 'Content-Type: application/json' -d '{"first_name":"X","last_name":"Y"}'    # 401

# İsimsiz → 422
curl -s -o /dev/null -w '%{http_code}\n' -b /tmp/c.txt -X PUT https://daily.kibusiness.co/app-api/me/profile \
  -H 'Content-Type: application/json' -d '{"phone":"123"}'                        # 422

# Geçerli güncelleme → 200
curl -s -b /tmp/c.txt -X PUT https://daily.kibusiness.co/app-api/me/profile \
  -H 'Content-Type: application/json' \
  -d '{"first_name":"Miraç","last_name":"Kılıç","phone":"+90 500 000 00 00","address":"Test Mah. No:1"}'
# {"ok":true}

# /me yanıtında görünüyor mu?
curl -s -b /tmp/c.txt https://daily.kibusiness.co/app-api/me | python3 -m json.tool | grep -E "first_name|last_name|phone|address"
```

### K2.4 — `/me/export` yeni alanları içeriyor (Fable'ın "DOĞRULA" maddesi)

```bash
curl -s -b /tmp/c.txt https://daily.kibusiness.co/app-api/me/export > /tmp/exp.json
python3 -c "
import json;d=json.load(open('/tmp/exp.json'))
s=d['subscriber']
print('anahtarlar:', sorted(s.keys()))
for k in ('first_name','last_name','phone','address'):
    assert k in s, f'EKSİK: {k}'
    print(k, '=', s[k])
print('SELECT * otomatik yansıması DOĞRULANDI — me.py:211 kod değişikliği gerekmedi')
"
```

### K2.5 — CSV / xlsx / Notion / Sheets dışa aktarımları

```bash
# Admin oturumu (PLAN_KONSOLIDE §D deseni ile /tmp/admin.txt)

# CSV — header ve enjeksiyon kaçışı
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/export/subscribers.csv -o /tmp/subs.csv
head -1 /tmp/subs.csv
# Beklenen: id,email,first_name,last_name,phone,address,status,consent_text_version,personalize,digest_mode,confirmed_at,unsubscribed_at,reminder_sent_at,created_at

# Formül enjeksiyonu testi: '=' ile başlayan bir isim kaydet, CSV'de ' ile kaçıldığını gör
curl -s -b /tmp/c.txt -X PUT https://daily.kibusiness.co/app-api/me/profile \
  -H 'Content-Type: application/json' -d '{"first_name":"=HYPERLINK(\"http://evil\")","last_name":"Test"}'
curl -s -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/export/subscribers.csv | grep HYPERLINK
# Beklenen: hücre '=HYPERLINK... şeklinde, başında tek tırnak

# xlsx — 200 ve kolon sayısı 14
curl -s -o /tmp/subs.xlsx -w '%{http_code}\n' -b /tmp/admin.txt https://daily.kibusiness.co/app-api/admin/export/subscribers.xlsx
docker compose exec -T api python -c "print('xlsx elle kontrol: openpyxl ile ilk satır 14 kolon olmalı')"

# Google Sheets tam export (aynı zamanda header MİGRASYONU — §2.4/K2.6)
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/integrations/gsheets/export

# Notion — property'ler Notion tarafında yoksa failed>0 döner (owner adımı, §2.2.6/b notu)
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/integrations/notion/export
docker compose logs --tail=30 api | grep -i notion
```

### K2.6 — Sheets header migrasyonu ve senkron formatının aynılığı

```bash
docker compose exec -T api python -c "
from app.gsheets_sync import _get_sheets_service, _get_spreadsheet_id
from app.exports import SHEET_HEADER
s=_get_sheets_service(); sid=_get_spreadsheet_id()
live=s.spreadsheets().values().get(spreadsheetId=sid, range=\"'Subscribed'!A1:N1\").execute().get('values',[[]])[0]
print('canlı header:', live)
print('beklenen    :', SHEET_HEADER)
assert live == SHEET_HEADER, 'HEADER UYUŞMUYOR — tam export tekrar çalıştırılmalı (K1.5)'
print('OK: manuel export ve gerçek zamanlı senkron AYNI formatı üretiyor')
"
```

### K2.7 — Statik site regresyonu

```bash
python3 generator/build.py
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/               # 200
curl -s https://daily.kibusiness.co/ | grep -c 'name="first_name"'                  # >=1
curl -s https://daily.kibusiness.co/ | grep -c 'name="last_name"'                   # >=1
curl -s https://daily.kibusiness.co/ | grep -c 'name="email"'                       # >=1
curl -s https://daily.kibusiness.co/hesap.html | grep -c 'btn-save-profile'          # >=1
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/api/latest.json # 200
curl -s -o /dev/null -w '%{http_code}\n' https://daily.kibusiness.co/arsiv.html      # 200
curl -s https://daily.kibusiness.co/ | grep -c "sendBeacon"                          # >=1 (Dalga B bozulmadı)
```

### K2.8 — Uçtan uca: yeni abone → confirm → Sheets satırında isim görünüyor

```bash
# K1.2 akışını çalıştır, ardından Sheets satırının C/D kolonlarında adı doğrula
docker compose exec -T api python -c "
from app.gsheets_sync import _get_sheets_service,_get_spreadsheet_id,_find_row_by_email
s=_get_sheets_service(); sid=_get_spreadsheet_id()
e='kibusiness.global+p3@gmail.com'
r=_find_row_by_email(s,sid,'Subscribed',e)
vals=s.spreadsheets().values().get(spreadsheetId=sid, range=f\"'Subscribed'!A{r}:F{r}\").execute()['values'][0]
print('satır:', vals)   # [id, email, 'Ayşe', 'Öztürk', '+90 555 111 22 33', 'Kadıköy, İstanbul']
"
```

### K2.9 — GERİ ALMA

```bash
# Test abonelerini sil
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db');c.execute('PRAGMA foreign_keys=ON')
c.execute(\"delete from subscribers where email like 'kibusiness.global+%'\");c.commit()
print(list(c.execute('select id,email,status,first_name from subscribers')))"
# Beklenen: yalnız (6,...) ve (13,...)

# Gerçek abonenin (id 6) test amaçlı değiştirilen profilini temizle
docker compose exec -T api python -c "
import sqlite3;c=sqlite3.connect('/app/data/kidaily.db')
c.execute(\"update subscribers set first_name=NULL,last_name=NULL,phone=NULL,address=NULL where id=6\");c.commit()
print(list(c.execute('select id,email,first_name,last_name from subscribers')))"

# Sheets'i gerçek duruma senkronla
curl -s -b /tmp/admin.txt -X POST https://daily.kibusiness.co/app-api/admin/integrations/gsheets/export

# Tam kod geri alma (gerekirse)
git -C /opt/ki-ecosystem/apps/Ki_Daily status
git -C /opt/ki-ecosystem/apps/Ki_Daily checkout -- api/ generator/ dist/hesap.html
docker compose up -d --build api && python3 generator/build.py
# NOT: eklenen DB kolonları geri alınmaz (SQLite DROP COLUMN riskli) —
# kolonlar nullable olduğu için eski kod onları görmezden gelir, zararsızdır.
```

---

## §2.5 Riskler / owner kararı gereken noktalar (§2)

| # | Risk / karar | Etki | Karar/öneri |
|---|---|---|---|
| **R2.1** | **Form büyümesi dönüşüm oranını düşürür.** Tek alanlı (e-posta) formdan 3 zorunlu + 2 opsiyonel alana geçmek, sektör verilerinde newsletter form dönüşümünde %20-40 düşüşe karşılık gelir. | Yeni abone kazanım hızı düşer | **ÖNERİLEN UX (§2.2.7/b'de kodlandı): kademeli açılım.** Ad + Soyad + E-posta görünür (3 alan, ad/soyad yan yana tek satır → görsel olarak 2 satır); telefon ve adres `<details>` içinde **kapalı** ("İsteğe bağlı: telefon ve adres"). Böylece varsayılan görünüm 2 satır + buton olarak kalır, opsiyonel alanlar dönüşümü etkilemez. **ALTERNATİF (owner tercih ederse): iki aşamalı akış** — form yalnız e-posta ister (dönüşüm korunur), ad/soyad `confirm` sonrası `/hesap` sayfasında `PUT /me/profile` ile toplanır. Bu alternatif §2.2.3'teki zorunluluğun `Optional` yapılmasını gerektirir. **OWNER KARARI.** |
| **R2.2** | **Dağıtım sırası hatası canlı aboneliği kırar.** Eski `dist/` HTML + yeni API = tüm abonelikler 422. | Kesinti | §2.3'teki sıra (HTML önce, API sonra) **zorunludur.** |
| **R2.3** | Mevcut 2 abonenin ismi yok; `NULL` kalır. | E-posta kişiselleştirmesi ("Merhaba {ad}") bu 2 kişide boş kalır | Şablonlarda `first_name or 'Merhaba'` gibi fallback kullanılmalı. Retroaktif zorlama **yok** (§2.1). Owner isterse bu 2 kişiye elle `UPDATE` yapabilir veya `PUT /me/profile` ile kendileri doldurur. |
| **R2.4** | **`consent_text_version` `'v2'`'ye çıkarılıyor.** Yeni veri kapsamı (isim/telefon/adres) yeni bir rıza metni gerektirir. | KVKK | §2.2.3'te `CONSENT_TEXT_VERSION='v2'` sabiti eklendi ve §2.2.7/c'de rıza metni yeni kapsamı sayacak şekilde güncellendi. Mevcut `v1` ve `legacy-n8n` abonelere **retroaktif uygulanmaz** — DB'de sürümleri korunur. **`/privacy` sayfasının da güncellenmesi gerekir — OWNER ADIMI, bu planın kapsamı dışında ama v2 rızasının geçerliliği buna bağlıdır.** |
| **R2.5** | Telefon/adres **hassas kişisel veri** ve artık Google Sheets'e (§1) ve Notion'a akıyor. | KVKK aktarım kapsamı, veri işleyen listesi | Gizlilik politikasında Google ve Notion'un veri işleyen olarak açıklanması gerekir. Owner istemezse: `sheet_row_for` içinde `phone`/`address` kolonları maskelenebilir (`'***'`) — bu §2.2.1'de tek satırlık bir değişiklik. **OWNER KARARI.** |
| **R2.6** | Notion database'inde "First Name"/"Last Name"/"Phone"/"Address" property'leri yoksa Notion export'ta o satırlar `failed` sayılır. | Notion export kısmen boş döner | **OWNER ADIMI:** Notion'da 4 property elle oluşturulmalı (tipler §2.2.6/b'de). Export çökmez, yalnız uyarı loglar. |
| **R2.7** | Telefon formatı doğrulanmıyor (sadece `max_length=32`). | Kirli veri | Kabul edildi — regex doğrulaması uluslararası formatlarda yanlış pozitif üretir. Owner isterse `^[0-9+()\s-]{7,32}$` eklenebilir. |
| **R2.8** | `dist/hesap.html` elle yazılmış (O6 mimari borcu) ve bu plan ona **üçüncü** kez dokunuyor. | Şablon/dist ayrışması derinleşiyor | Devralınan borç, bu planda çözülmüyor. Ayrı iş olarak `generator/templates/hesap.html` oluşturulması önerilir. |

---

## §3 Değişen dosyaların özet listesi

| # | Dosya | İşlem | Bölüm |
|---|---|---|---|
| 1 | `api/app/exports.py` | **Yeniden yazıldı** — `EXPORT_COLUMNS`, `SHEET_HEADER`, `sheet_row_for()`, `get_subscriber_for_export()` | §2.2.1 |
| 2 | `api/app/db.py` | 4 `_ensure_column` satırı | §2.2.2 |
| 3 | `api/schema.sql` | Yalnız açıklama yorumu | §2.2.2 |
| 4 | **`api/app/gsheets_sync.py`** | **YENİ DOSYA** (~250 satır) | §1.2 |
| 5 | `api/app/routers/subs.py` | import, `SubscribeRequest`, INSERT/UPDATE, 2× `add_task`, `unsubscribe_post` imzası | §1.3 + §2.2.3 |
| 6 | `api/app/routers/me.py` | `/me` SELECT+yanıt, **YENİ `PUT /me/profile`** | §2.2.4 |
| 7 | `api/app/routers/admin_dashboard.py` | CSV/xlsx kolon listeleri → `EXPORT_COLUMNS` | §2.2.5 |
| 8 | `api/app/routers/integrations.py` | Notion properties, Sheets header/row → paylaşılan yardımcı | §2.2.6 |
| 9 | `generator/templates/base.html` | CSS, form alanları, rıza metni, JS gövdesi | §2.2.7 |
| 10 | `dist/hesap.html` | Profil kartı + JS (doldurma & kaydetme) | §2.2.8 |

**Yeni Python bağımlılığı: YOK.** **Yeni container: YOK.** **Yeni tablo: YOK.**
**`requirements.txt` değişmiyor.**
