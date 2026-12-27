"""D1 — Tek doğruluk kaynağı: 5 katmanlı rol modeli (Free + Pro 100 TL/ay dahil).

subscribers.role / sessions.role alanlarını yorumlamak için TEK yer burasıdır.
"""

ROLES = ("newsletter", "kbd", "pro", "editor", "admin")

ROLE_RANK = {"newsletter": 0, "kbd": 1, "pro": 2, "editor": 3, "admin": 4}

ROLE_LABELS_TR = {
    "newsletter": "Ücretsiz Abone",
    "kbd": "Ücretsiz Üye",
    "pro": "Pro Destekçi (100 ₺/ay)",
    "editor": "Editör",
    "admin": "Yönetici",
}


def normalize_role(value) -> str:
    """Bilinmeyen/boş değeri güvenli varsayılana indirger."""
    if value in ROLES:
        return value
    return "newsletter"


def has_at_least(role, minimum) -> bool:
    """role, minimum rolün yetkilerini kapsıyor mu (rütbe karşılaştırması)."""
    return ROLE_RANK.get(normalize_role(role), 0) >= ROLE_RANK.get(normalize_role(minimum), 0)


def is_member(role) -> bool:
    """KBD ve üzeri (kbd/pro/editor/admin) — kişiselleştirilmiş özelliklere erişimi olan roller."""
    return has_at_least(role, "kbd")


def is_pro(role) -> bool:
    """Pro Destekçi ve üzeri (pro/editor/admin) — gelişmiş filtreleme ve anlık uyarılar."""
    return has_at_least(role, "pro")


def role_label(role) -> str:
    return ROLE_LABELS_TR.get(normalize_role(role), ROLE_LABELS_TR["newsletter"])
