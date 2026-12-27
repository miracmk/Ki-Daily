class Article {
  final String headline;
  final String ozet;
  final String detay;
  final String? imageUrl;
  final String sourceName;
  final String? sourceUrl;
  final String bolge;
  final String? ilgiAlani;
  final String section;
  final String slug;
  final String url;

  const Article({
    required this.headline,
    required this.ozet,
    required this.detay,
    this.imageUrl,
    required this.sourceName,
    this.sourceUrl,
    required this.bolge,
    this.ilgiAlani,
    required this.section,
    required this.slug,
    required this.url,
  });

  factory Article.fromJson(Map<String, dynamic> json) {
    return Article(
      headline: (json['headline'] ?? '') as String,
      ozet: (json['ozet'] ?? '') as String,
      detay: (json['detay'] ?? '') as String,
      imageUrl: json['image_url'] as String?,
      sourceName: (json['source_name'] ?? 'Ki Daily') as String,
      sourceUrl: json['source_url'] as String?,
      bolge: (json['bolge'] ?? 'TR') as String,
      ilgiAlani: json['ilgi_alani'] as String?,
      section: (json['section'] ?? 'Genel') as String,
      slug: (json['slug'] ?? '') as String,
      url: (json['url'] ?? '') as String,
    );
  }
}

class Edition {
  final int issue;
  final String date;
  final String weekdayTr;
  final String dateDisplay;
  final List<Article> articles;

  const Edition({
    required this.issue,
    required this.date,
    required this.weekdayTr,
    required this.dateDisplay,
    required this.articles,
  });

  factory Edition.fromJson(Map<String, dynamic> json) {
    final raw = (json['articles'] as List<dynamic>? ?? []);
    return Edition(
      issue: (json['issue'] ?? 0) as int,
      date: (json['date'] ?? '') as String,
      weekdayTr: (json['weekday_tr'] ?? '') as String,
      dateDisplay: (json['date_display'] ?? '') as String,
      articles: raw
          .whereType<Map<String, dynamic>>()
          .map(Article.fromJson)
          .toList(growable: false),
    );
  }
}
