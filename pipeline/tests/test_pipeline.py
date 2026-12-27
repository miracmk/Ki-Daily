import sys
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ingest
import llm_router
import pipeline_lock
import quality_gate


class PipelineTests(unittest.TestCase):
    def test_validate_article_passes_valid(self):
        ok, reason = quality_gate.validate_article(
            "TCMB politika faizini sabit tutma kararı aldı",
            "Merkez Bankası Para Politikası Kurulu piyasa beklentilerine paralel olarak faizi sabit bıraktı.",
            "Türkiye Cumhuriyet Merkez Bankası (TCMB) Para Politikası Kurulu toplantısının ardından yapılan resmi açıklamada, enflasyon görünümü ve iç talep dengesi gözetilerek politika faizinin sabit tutulduğu bildirildi.",
        )
        self.assertTrue(ok)
        self.assertEqual(reason, "ok")

    def test_validate_article_rejects_short_or_caps(self):
        ok_short, _ = quality_gate.validate_article("Kısa", "Çok kısa özet metni burada.", "Kısa detay")
        self.assertFalse(ok_short)

        ok_caps, reason_caps = quality_gate.validate_article(
            "TAMAMEN BÜYÜK HARFLİ BAŞLIK ÖRNEĞİ",
            "Yeterince uzun bir özet cümlesi burada yer alıyor.",
            "Bu haber metni yüz yirmi karakterden uzun olacak şekilde hazırlanmış örnek bir test metnidir ve kalite kapısı kontrolünden geçmektedir.",
        )
        self.assertFalse(ok_caps)
        self.assertEqual(reason_caps, "headline_all_caps")

    def test_source_diversity_cap(self):
        items = [
            {"id": 1, "source_name": "Reuters"},
            {"id": 2, "source_name": "Reuters"},
            {"id": 3, "source_name": "Reuters"},
            {"id": 4, "source_name": "Reuters"},
            {"id": 5, "source_name": "Bloomberg"},
        ]
        capped = quality_gate.apply_source_diversity_cap(items, max_per_source=3)
        self.assertEqual([x["id"] for x in capped], [1, 2, 3, 5])

    def test_format_relative_tr(self):
        now = 1_700_000_000
        self.assertEqual(quality_gate.format_relative_tr(now - 20, now=now), "Az önce")
        self.assertEqual(quality_gate.format_relative_tr(now - 720, now=now), "12 dk önce")
        self.assertEqual(quality_gate.format_relative_tr(now - 7200, now=now), "2 sa önce")
        self.assertEqual(quality_gate.format_relative_tr(now - 172800, now=now), "2 gün önce")

    def test_pipeline_lock_acquires_and_releases(self):
        with pipeline_lock.pipeline_lock(wait_seconds=1) as acquired:
            self.assertTrue(acquired)

    def test_cloudflare_openai_choices_extract(self):
        payload = {
            "success": True,
            "result": {
                "choices": [
                    {"message": {"content": '{"ok": true}'}},
                ]
            },
        }
        extracted = llm_router._extract_cloudflare_result(payload, "@cf/qwen/qwen3.8-27b")
        parsed = llm_router._parse_json_payload(extracted, expect="dict")
        self.assertEqual(parsed, {"ok": True})

    def test_llm_router_retry_after_cooldown(self):
        state = {"date": "2026-12-27", "cooldowns": {}, "stats": {}}
        resp = MagicMock()
        resp.status_code = 429
        resp.headers = {"Retry-After": "120"}
        before = time.time()
        llm_router._apply_http_cooldown("groq", "qwen/qwen3.8-27b", resp, state)
        until = llm_router._get_cooldown_until("groq", "qwen/qwen3.8-27b", state)
        self.assertGreaterEqual(until, before + 115)
        self.assertLessEqual(until, before + 130)

    def test_fetch_feed_with_status_304_not_modified(self):
        resp = MagicMock()
        resp.status_code = 304
        with patch.object(ingest.requests, "get", return_value=resp):
            entries, status = ingest.fetch_feed_with_status("https://example.com/rss")
        self.assertEqual(entries, [])
        self.assertEqual(status, "not_modified")


if __name__ == "__main__":
    unittest.main()
