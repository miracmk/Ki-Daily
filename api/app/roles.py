"""D1 — Tek doğruluk kaynağı: 4 katmanlı rol modeli.

Şu ana kadar rol bilgisi iki bağımsız bayrakta dağınıktı (subscribers.personalize,
sessions.is_admin). Bu modül onların yerini almaz — subscribers.role / sessions.role
alanlarını yorumlamak için TEK yer burasıdır, böylece "3 kaynaktan çelişkili rol"
riski (bkz. proje hafızası) tek bir noktada kapanır.
"""

ROLES = ("newsletter", "kbd", "editor", "admin")

ROLE_RANK = {"newsletter": 0, "kbd": 1, "editor": 2, "admin": 3}

ROLE_LABELS_TR = {
    "newsletter": "Bülten Abonesi",
    "kbd": "KBD Abonesi",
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
    """KBD ve üzeri (kbd/editor/admin) — kişiselleştirilmiş özelliklere erişimi olan roller."""
    return has_at_least(role, "kbd")


def role_label(role) -> str:
    return ROLE_LABELS_TR.get(normalize_role(role), ROLE_LABELS_TR["newsletter"])
