"""Bölge/vertikal başına yüksek güven notlu RSS kaynakları.

Bölge adları apps/Ki_Daily/generator/build.py::BOLGE_ORDER ile birebir
eşleşmeli, aksi halde site derlemesinde haberler doğru sütuna düşmez.

Her bölge için hem uluslararası hem de o ülkenin/bölgenin kendi yerel/
ulusal kaynağı bulunur — amaç sadece küresel manşetleri değil, o bölgenin
kendi iç gündemini (ekonomi, siyaset, hukuk/mevzuat, toplum) de yakalayarak
derinlik sağlamak. Tüm URL'ler 2026-09 itibarıyla canlı test edildi;
denenip 403/404/boş dönen adaylar (ör. Politico US, Euractiv, Global
Times, Khaleej Times, Gulf News, Reuters, AP) bilerek dışarıda bırakıldı.
"""

# 2026-09-06 — 9 bölge → 12 bölge (owner taksonomisi). Anahtarlar artık kod
# (TR/USA/UK/EU/DE/FR/MNE/RS/RU/ASIA/UAE_MENA/LATAM) — Türkçe isim DEĞİL,
# `/` içermez (apps/Ki_Daily/generator/build.py'deki slug özel-durumunu
# gereksizleştirir). Çin+Tayland ASIA'da birleşti (geri dönüşü olmayan bir
# birleşme — bkz. db.py:bolge_legacy, eski değer orada korunuyor).
# DE/FR/MNE/RS/LATAM'ın kaynakları bu oturumda gerçek curl ile doğrulandı
# (114 aday test edildi, 45'i 403/404 ile elendi — bkz. Hermes vault
# TAKSONOMI_GECIS_PLANI.md).
FEEDS: dict[str, list[tuple[str, str]]] = {
    # (görünen kaynak adı, RSS URL)
    "TR": [
        ("Anadolu Ajansı - Güncel", "https://www.aa.com.tr/tr/rss/default?cat=guncel"),
        ("Anadolu Ajansı - Ekonomi", "https://www.aa.com.tr/tr/rss/default?cat=ekonomi"),
        ("Anadolu Ajansı - Dünya", "https://www.aa.com.tr/tr/rss/default?cat=dunya"),
        ("Hürriyet - Gündem", "https://www.hurriyet.com.tr/rss/gundem"),
        ("NTV - Gündem", "https://www.ntv.com.tr/gundem.rss"),
        ("Bloomberg HT", "https://www.bloomberght.com/rss"),
        ("Sözcü", "https://www.sozcu.com.tr/feeds-son-dakika"),
    ],
    "USA": [
        ("NYT Business", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"),
        ("WSJ Markets", "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain"),
        ("NPR", "https://feeds.npr.org/1001/rss.xml"),
        ("BBC - US & Canada", "https://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml"),
        ("The Hill (siyaset/hukuk)", "https://thehill.com/feed/"),
        ("MarketWatch (ekonomi)", "http://feeds.marketwatch.com/marketwatch/topstories/"),
    ],
    "UK": [
        ("BBC - UK", "https://feeds.bbci.co.uk/news/uk/rss.xml"),
        ("The Guardian - UK", "https://www.theguardian.com/uk/rss"),
        ("Sky News - UK", "https://feeds.skynews.com/feeds/rss/uk.xml"),
        ("The Independent - UK", "https://www.independent.co.uk/news/uk/rss"),
    ],
    "EU": [
        ("BBC - Europe", "https://feeds.bbci.co.uk/news/world/europe/rss.xml"),
        ("EUobserver", "https://euobserver.com/rss"),
        ("Euronews — Europe", "https://www.euronews.com/rss?level=theme&name=news"),
        ("France 24 — Europe (EN)", "https://www.france24.com/en/europe/rss"),
        ("DW — Europe (EN)", "https://rss.dw.com/rdf/rss-en-eu"),
    ],
    "DE": [
        ("Spiegel — Schlagzeilen", "https://www.spiegel.de/schlagzeilen/index.rss"),
        ("Tagesschau", "https://www.tagesschau.de/xml/rss2/"),
        ("Welt", "https://www.welt.de/feeds/latest.rss"),
        ("Handelsblatt (ekonomi)", "https://www.handelsblatt.com/contentexport/feed/top-themen"),
        ("Heise (teknoloji)", "https://www.heise.de/newsticker/heise-atom.xml"),
    ],
    "FR": [
        ("Le Monde", "https://www.lemonde.fr/rss/une.xml"),
        ("France 24 (FR)", "https://www.france24.com/fr/rss"),
        ("Numerama (teknoloji)", "https://www.numerama.com/feed/"),
        ("Maddyness (girişimcilik)", "https://www.maddyness.com/feed/"),
    ],
    "MNE": [
        ("Vijesti", "https://www.vijesti.me/rss"),
        ("RTCG Vijesti", "https://rtcg.me/rss/"),
        ("Aktuelno.me", "https://www.aktuelno.me/feed/"),
        ("Bankar.me (finans)", "https://www.bankar.me/feed/"),
        ("Google News — Karadağ Ekonomi", "https://news.google.com/rss/search?q=Crna+Gora+ekonomija&hl=sr&gl=ME&ceid=ME:sr"),
    ],
    "RS": [
        ("Danas", "https://www.danas.rs/feed/"),
        ("N1 Info", "https://n1info.rs/feed/"),
        ("Netokracija Srbija (teknoloji)", "https://www.netokracija.rs/feed"),
        ("Biznis.rs (ekonomi)", "https://biznis.rs/feed/"),
    ],
    "RU": [
        ("TASS (resmi, EN)", "https://tass.com/rss/v2.xml"),
        ("The Moscow Times", "https://www.themoscowtimes.com/rss/news"),
        ("Meduza (bağımsız, EN)", "https://meduza.io/rss/en/all"),
        ("The Bell (bağımsız iş dünyası, EN)", "https://en.thebell.io/feed/"),
    ],
    "ASIA": [
        ("Nikkei Asia", "https://asia.nikkei.com/rss/feed/nar"),
        ("Channel NewsAsia (CNA)", "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml"),
        ("The Japan Times", "https://www.japantimes.co.jp/feed/"),
        ("SCMP — China", "https://www.scmp.com/rss/318198/feed"),
        ("BBC - Asia", "https://feeds.bbci.co.uk/news/world/asia/rss.xml"),
        ("Bangkok Post", "https://www.bangkokpost.com/rss/data/topstories.xml"),
        ("Xinhua (resmi)", "http://www.xinhuanet.com/english/rss/worldrss.xml"),
    ],
    "UAE_MENA": [
        ("Middle East Eye", "https://www.middleeasteye.net/rss"),
        ("BBC - Middle East", "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml"),
        ("Al Jazeera (EN)", "https://www.aljazeera.com/xml/rss/all.xml"),
    ],
    "LATAM": [
        ("MercoPress (bölgesel)", "https://en.mercopress.com/rss"),
        ("LatamList (girişimcilik/tekno)", "https://latamlist.com/feed/"),
        ("Clarín (Arjantin)", "https://www.clarin.com/rss/lo-ultimo/"),
    ],
}

# 2026-09-05, owner talebi — "ilgi alanı" (konu başlığı) taksonomisi, BÖLGEDEN
# TAMAMEN AYRI bir boyut (apps/Ki_Daily/dist/hesap.html:ILGI_ALANI_LIST ile
# birebir eşleşmeli — 20 temel gazetecilik ilgi alanı). Buradaki kaynaklar
# konu bazlı, çoğu global/İngilizce (bölgeye özgü konu+dil kombinasyonunda
# gerçek RSS feed'i genelde yok — ör. "Tayland Mimarisi" için ayrı bir feed
# mevcut değil, bu yüzden konu bazlı kaynaklar bölgeden bağımsız tutuldu).
# Tüm URL'ler 2026-09-05'te curl ile canlı test edildi (HTTP 200 + <rss>/<feed>
# içeriği doğrulandı); denenip 403/404/bağlantı hatası dönen adaylar (ör.
# VentureBeat AI, BoF, Medical News Today, Energy Voice, Property Week, Inman,
# The Real Deal, Top Gear RSS, Travel Weekly, THE, Legal Cheek, PhocusWire)
# bilerek dışarıda bırakıldı.
#
# ÖNEMLİ — HENÜZ AKIŞA (ingest.py) BAĞLANMADI: ingest.py şu an SADECE bölge
# sınıflandırması yapıyor (classify_with_model, 9 sabit bölgeden birini
# seçiyor); "konu" diye ayrı bir sınıflandırma boyutu YOK. Bu kaynakların
# gerçekten çekilip makalelere konu etiketi (article.konu / topic_key) olarak
# işlenmesi için ingest.py + writer.py + apps/Ki_Daily/generator/build.py
# zincirine yeni bir alan eklenmesi gerekiyor — bu, canlı (dakikada 1 çalışan)
# bir cron pipeline'ına dokunmak demek ve ayrı, dikkatli bir dalga gerektiriyor.
# Bu commit SADECE araştırma+doğrulama kısmını teslim ediyor.
# 2026-09-06 — owner'ın kanonik 25'lik listesine göç (eski 23'lük organik
# liste yeniden adlandırıldı/birleştirildi). Kayıplı birleşmeler (Opus
# önerisi, owner onayladı): Yapay Zeka→Teknoloji, Enerji→Çevre/İklim,
# Mimari→Kültür/Sanat, Ev Ekonomisi→Yaşam/Sosyal Yaşam, Moda→Magazin/Cemiyet.
# E-Ticaret owner talebiyle 25. kalem olarak EKLENDİ (yeni 24'lük listede
# yoktu). Kaynaksız kalanlar (Medya/Televizyon, Kadın/Aile) — gerçek/çalışan
# bir RSS bulunamadı, sahte URL eklenmedi; bölgelerdeki "kaynaksız" mantığıyla
# aynı: liste/sayaçta görünür (0 ile), site "Yakında" gösterir.
TOPIC_FEEDS: dict[str, list[tuple[str, str]]] = {
    "Gündem/Son Dakika": [
        ("Anadolu Ajansı Güncel", "https://www.aa.com.tr/tr/rss/default?cat=guncel"),
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("Euronews", "https://www.euronews.com/rss"),
    ],
    "Siyaset/Politika": [
        ("BBC Politics", "https://feeds.bbci.co.uk/news/politics/rss.xml"),
        ("The Guardian Politics", "https://www.theguardian.com/politics/rss"),
        ("The Hill", "https://thehill.com/feed/"),
    ],
    "Dünya/Dış Haberler": [
        # 2026-09-06 — yeni kalem, curl ile doğrulanan genel dünya feed'leri.
        ("CNN World", "http://rss.cnn.com/rss/edition_world.rss"),
        ("DW — Tüm Haberler (EN)", "https://rss.dw.com/rdf/rss-en-all"),
        ("EUobserver", "https://euobserver.com/rss"),
    ],
    "Ekonomi/Finans": [
        ("NYT Economy", "https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml"),
        ("The Economist Finance", "https://www.economist.com/finance-and-economics/rss.xml"),
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ("The Guardian Business", "https://www.theguardian.com/uk/business/rss"),
        ("Bloomberg Markets", "https://feeds.bloomberg.com/markets/news.rss"),
        ("Handelsblatt", "https://www.handelsblatt.com/contentexport/feed/schlagzeilen"),
        ("Financial Times", "https://www.ft.com/rss/home"),
    ],
    "Teknoloji": [
        ("TechCrunch", "https://techcrunch.com/feed/"),
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("The Verge", "https://www.theverge.com/rss/index.xml"),
        ("Webtekno", "https://www.webtekno.com/rss.xml"),
        ("ShiftDelete.Net", "https://www.shiftdelete.net/feed"),
        ("Heise Online", "https://www.heise.de/rss/heise-atom.xml"),
        ("TechCrunch — AI", "https://techcrunch.com/tag/artificial-intelligence/feed/"),
        ("MIT Technology Review — AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed"),
        ("Ars Technica — AI", "https://arstechnica.com/ai/feed/"),
    ],
    "Bilim/Uzay": [
        ("NASA Breaking News", "https://www.nasa.gov/rss/dyn/breaking_news.rss"),
        ("ScienceDaily — Top Science", "https://www.sciencedaily.com/rss/top/science.xml"),
        ("Phys.org", "https://phys.org/rss-feed/"),
        ("Space.com", "https://www.space.com/feeds/all"),
        ("BBC Science & Environment", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
        ("The Guardian Science", "https://www.theguardian.com/science/rss"),
    ],
    "Spor": [
        ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
        ("The Guardian Sport", "https://www.theguardian.com/uk/sport/rss"),
        ("Sky Sports", "https://www.skysports.com/rss/12040"),
        ("Fotomaç", "https://www.fotomac.com.tr/rss/anasayfa.xml"),
        ("ESPN", "https://www.espn.com/espn/rss/news"),
    ],
    "Otomotiv": [
        ("Autocar", "https://www.autocar.co.uk/rss"),
        ("Motor1", "https://www.motor1.com/rss/news/all/"),
        ("Carscoops", "https://www.carscoops.com/feed/"),
        ("Motor1 Türkiye", "https://tr.motor1.com/rss/news/all/"),
        ("Auto Motor und Sport", "https://www.auto-motor-und-sport.de/rss/news/"),
    ],
    "Seyahat/Turizm": [
        ("Skift", "https://skift.com/feed/"),
        ("The Guardian Travel", "https://www.theguardian.com/travel/rss"),
        ("Simple Flying", "https://simpleflying.com/feed/"),
        ("Yolculuk Terapisi", "https://www.yolculukterapisi.com/feed/"),
    ],
    "Yemek/Gastronomi": [
        ("Eater", "https://www.eater.com/rss/index.xml"),
        ("Bon Appétit", "https://www.bonappetit.com/feed/rss"),
        ("Saveur", "https://www.saveur.com/feed/"),
    ],
    "Emlak/Gayrimenkul": [
        ("HousingWire", "https://www.housingwire.com/feed/"),
        ("The Guardian Property", "https://www.theguardian.com/money/property/rss"),
        ("Bisnow", "https://www.bisnow.com/rss"),
        ("Sahibinden Blog", "https://blog.sahibinden.com/feed/"),
    ],
    "Yaşam/Sosyal Yaşam": [
        ("The Guardian Money", "https://www.theguardian.com/money/rss"),
        ("NerdWallet", "https://www.nerdwallet.com/blog/feed/"),
        ("Which? News", "https://www.which.co.uk/news/feed"),
    ],
    "Kültür/Sanat": [
        ("BBC Entertainment & Arts", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
        ("The Guardian Art & Design", "https://www.theguardian.com/artanddesign/rss"),
        ("ArchDaily", "https://www.archdaily.com/rss/"),
        ("Dezeen", "https://www.dezeen.com/feed/"),
    ],
    "Magazin/Cemiyet": [
        ("The Guardian Fashion", "https://www.theguardian.com/fashion/rss"),
        ("WWD", "https://wwd.com/feed/"),
        ("Fashionista", "https://fashionista.com/feed"),
    ],
    "Sağlık/Beslenme": [
        ("BBC Health", "https://feeds.bbci.co.uk/news/health/rss.xml"),
        ("The Guardian Health", "https://www.theguardian.com/society/health/rss"),
        ("STAT News", "https://www.statnews.com/feed/"),
    ],
    "Eğitim/Kariyer": [
        ("The Guardian Education", "https://www.theguardian.com/education/rss"),
        ("BBC Education", "https://feeds.bbci.co.uk/news/education/rss.xml"),
        ("Inside Higher Ed", "https://www.insidehighered.com/rss.xml"),
    ],
    "Çevre/İklim": [
        ("The Guardian Environment", "https://www.theguardian.com/environment/rss"),
        ("Carbon Brief", "https://www.carbonbrief.org/feed/"),
        ("BBC Science & Environment", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
        ("The Guardian Energy", "https://www.theguardian.com/environment/energy/rss"),
        ("OilPrice.com", "https://oilprice.com/rss/main"),
        ("Renewable Energy World", "https://www.renewableenergyworld.com/feed/"),
    ],
    "Hava Durumu/Meteoroloji": [
        ("Google News — MGM (site:mgm.gov.tr)", "https://news.google.com/rss/search?q=site:mgm.gov.tr&hl=tr&gl=TR&ceid=TR:tr"),
        ("Google News — İklim & Hava", "https://news.google.com/rss/search?q=meteoroloji+hava+durumu+iklim&hl=tr&gl=TR&ceid=TR:tr"),
        ("The Guardian Weather", "https://www.theguardian.com/uk/weather/rss"),
    ],
    "Hukuk/Adliye": [
        ("The Guardian Law", "https://www.theguardian.com/law/rss"),
        ("Above the Law", "https://abovethelaw.com/feed/"),
        ("ABA Journal", "https://www.abajournal.com/rss"),
    ],
    "Medya/Televizyon": [
        ("Variety", "https://variety.com/feed/"),
        ("The Hollywood Reporter", "https://www.hollywoodreporter.com/feed/"),
        ("Nieman Lab", "https://www.niemanlab.org/feed/"),
    ],
    "Kadın/Aile": [
        ("UN Women", "https://www.unwomen.org/en/rss-feeds/news"),
        ("The Guardian Family", "https://www.theguardian.com/lifeandstyle/family/rss"),
        ("The Guardian Women", "https://www.theguardian.com/lifeandstyle/women/rss"),
    ],
    "Finans/Kripto Para/Borsa": [
        ("MarketWatch", "https://feeds.marketwatch.com/marketwatch/topstories/"),
        ("Investing.com", "https://www.investing.com/rss/news.rss"),
        ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
        ("Cointelegraph", "https://cointelegraph.com/rss"),
    ],
    "Savunma Sanayi/Askeri": [
        ("Breaking Defense", "https://breakingdefense.com/feed/"),
        ("Defense News", "https://www.defensenews.com/arc/outboundfeeds/rss/"),
        ("Savunma Sanayi ST", "https://www.savunmasanayist.com/feed/"),
        ("Google News — Savunma Sanayi", "https://news.google.com/rss/search?q=savunma+sanayi&hl=tr&gl=TR&ceid=TR:tr"),
    ],
    "Startup/Girişimcilik": [
        ("TechCrunch — Startups", "https://techcrunch.com/category/startups/feed/"),
        ("Inc.com", "https://www.inc.com/rss/"),
        ("Entrepreneur", "https://www.entrepreneur.com/latest.rss"),
    ],
    "E-Ticaret": [
        ("Modern Retail", "https://www.modernretail.co/feed/"),
        ("Retail Dive", "https://www.retaildive.com/feeds/news/"),
        ("TechCrunch — E-Commerce", "https://techcrunch.com/tag/e-commerce/feed/"),
        ("Digital Commerce 360", "https://www.digitalcommerce360.com/feed/"),
        ("Practical Ecommerce", "https://www.practicalecommerce.com/feed"),
        ("Internet Retailing", "https://internetretailing.net/feed/"),
    ],
}

ILGI_ALANLARI: list[str] = list(TOPIC_FEEDS.keys())
