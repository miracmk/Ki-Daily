#!/bin/bash
set -euo pipefail

# DNS Health Check (Dalga E/11)
# SPF, DKIM, DMARC kayıtlarının varlığını ve geçerliliğini kontrol et
# daily.kibusiness.co için

DOMAIN="kibusiness.co"
MAIL_DOMAIN="mail.kibusiness.co"
LOG_FILE="/var/log/kidaily-dns-check.log"

log() {
  echo "[$(date +'%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

check_spf() {
  log "SPF kaydı kontrol ediliyor: $DOMAIN"
  if dig +short $DOMAIN TXT | grep -q "v=spf1"; then
    log "✓ SPF kaydı: OK"
    return 0
  else
    log "✗ SPF kaydı: YOK"
    return 1
  fi
}

check_dkim() {
  log "DKIM kaydı kontrol ediliyor"
  # Tipik DKIM selector: default, k1, sendgrid, etc.
  local found=0
  for selector in default k1 sendgrid mailgun selector1; do
    if dig +short $selector._domainkey.$DOMAIN TXT | grep -q "v=DKIM1"; then
      log "✓ DKIM kaydı ($selector): OK"
      found=1
      break
    fi
  done
  if [ $found -eq 0 ]; then
    log "✗ DKIM kaydı: YOK (herhangi bir selector)"
    return 1
  fi
  return 0
}

check_dmarc() {
  log "DMARC kaydı kontrol ediliyor"
  if dig +short _dmarc.$DOMAIN TXT | grep -q "v=DMARC1"; then
    log "✓ DMARC kaydı: OK"
    return 0
  else
    log "✗ DMARC kaydı: YOK"
    return 1
  fi
}

check_mx() {
  log "MX kaydı kontrol ediliyor"
  if dig +short $DOMAIN MX | grep -q "."; then
    log "✓ MX kaydı: OK"
    log "  MX kayıtları:"
    dig +short $DOMAIN MX | tee -a "$LOG_FILE"
    return 0
  else
    log "✗ MX kaydı: YOK"
    return 1
  fi
}

check_ptr() {
  log "PTR kaydı kontrol ediliyor ($MAIL_DOMAIN)"
  # -x bir IP adresi bekler, domain adı DEĞİL — önce MAIL_DOMAIN'in A kaydını çöz,
  # sonra o IP'nin PTR'ının MAIL_DOMAIN'e geri döndüğünü doğrula.
  local mail_ip
  mail_ip=$(dig +short "$MAIL_DOMAIN" A | head -1)
  if [ -z "$mail_ip" ]; then
    log "✗ PTR kaydı: $MAIL_DOMAIN için A kaydı bulunamadı"
    return 1
  fi
  if dig +short -x "$mail_ip" 2>/dev/null | grep -qi "$MAIL_DOMAIN"; then
    log "✓ PTR kaydı: OK ($mail_ip -> $MAIL_DOMAIN)"
    return 0
  else
    log "✗ PTR kaydı: YOK veya uyuşmuyor ($mail_ip için reverse DNS $MAIL_DOMAIN vermiyor)"
    return 1
  fi
}

# Main
log "========================================"
log "Ki Daily DNS Sağlık Kontrolü Başlangıç"
log "========================================"

exit_code=0

check_spf || exit_code=$?
check_dkim || exit_code=$?
check_dmarc || exit_code=$?
check_mx || exit_code=$?
check_ptr || exit_code=$?

log "========================================"
if [ $exit_code -eq 0 ]; then
  log "✓ TÜM KONTROLLER BAŞARILI"
else
  log "✗ BAZILARI BAŞARISIZ (hata kodu: $exit_code)"
fi
log "========================================"

exit $exit_code
