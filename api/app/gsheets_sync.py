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
