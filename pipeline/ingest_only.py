#!/usr/bin/env python3
"""Gün içi sık aralıklarla (örn. her 30 dk) sadece RSS taraması yapar.

Sabah/Akşam Ajansı (run_agency.py) yazım+yayın işini yapar; bu script
sadece news_archive.db'yi taze tutar ki ajans çalıştığında zaten
sınıflandırılmış, taze bir haber havuzu bulsun.
"""
import sys

import db
import ingest

if __name__ == "__main__":
    stats = ingest.run()
    print(stats)
    db.log_run(None, "ingest_only", True, str(stats))
    sys.exit(0)
