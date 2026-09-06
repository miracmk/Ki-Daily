"""D6 (madde 15) — Tepki butonları için sabitler. CHECK constraint kullanılmıyor
(SQLite'ta sonradan eklenemez), geçerli değer listesi burada + Pydantic Literal'de."""

REACTIONS = ("onemli", "ilginc", "katilmiyorum", "tesekkur")

REACTION_LABELS_TR = {
    "onemli": "🔥 Önemli",
    "ilginc": "💡 İlginç",
    "katilmiyorum": "🤔 Katılmıyorum",
    "tesekkur": "🙏 Teşekkürler",
}
