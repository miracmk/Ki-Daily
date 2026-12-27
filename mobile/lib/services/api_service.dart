import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import '../models/edition.dart';

class EditionSummary {
  final int issue;
  final String date;
  final String weekdayTr;
  final String dateDisplay;
  final int articleCount;

  const EditionSummary({
    required this.issue,
    required this.date,
    required this.weekdayTr,
    required this.dateDisplay,
    required this.articleCount,
  });

  factory EditionSummary.fromJson(Map<String, dynamic> json) {
    return EditionSummary(
      issue: (json['issue'] ?? 0) as int,
      date: (json['date'] ?? '') as String,
      weekdayTr: (json['weekday_tr'] ?? '') as String,
      dateDisplay: (json['date_display'] ?? '') as String,
      articleCount: (json['article_count'] ?? 0) as int,
    );
  }
}

class ApiService {
  static const String baseUrl = 'https://daily.kibusiness.co';
  static const String _cacheKeyLatest = 'cached_latest_json';

  Future<Edition> fetchLatestEdition() async {
    return fetchEdition(null);
  }

  Future<Edition> fetchEdition(int? issue) async {
    final path = issue == null ? '/api/latest.json' : '/api/$issue.json';
    try {
      final resp = await http
          .get(Uri.parse('$baseUrl$path'))
          .timeout(const Duration(seconds: 15));
      if (resp.statusCode != 200) {
        throw Exception('Sunucu hatası: ${resp.statusCode}');
      }
      final body = utf8.decode(resp.bodyBytes);
      if (issue == null) {
        final prefs = await SharedPreferences.getInstance();
        await prefs.setString(_cacheKeyLatest, body);
      }
      return Edition.fromJson(jsonDecode(body) as Map<String, dynamic>);
    } catch (e) {
      if (issue == null) {
        final prefs = await SharedPreferences.getInstance();
        final cached = prefs.getString(_cacheKeyLatest);
        if (cached != null && cached.isNotEmpty) {
          return Edition.fromJson(jsonDecode(cached) as Map<String, dynamic>);
        }
      }
      rethrow;
    }
  }

  Future<List<EditionSummary>> fetchArchiveIndex() async {
    final resp = await http
        .get(Uri.parse('$baseUrl/api/index.json'))
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode != 200) {
      throw Exception('Arşiv yüklenemedi: ${resp.statusCode}');
    }
    final decoded = jsonDecode(utf8.decode(resp.bodyBytes)) as List<dynamic>;
    return decoded
        .whereType<Map<String, dynamic>>()
        .map(EditionSummary.fromJson)
        .toList(growable: false);
  }

  Future<List<Article>> fetchLiveFeed() async {
    final resp = await http
        .get(Uri.parse('$baseUrl/api/live.json'))
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode != 200) {
      throw Exception('Canlı akış yüklenemedi: ${resp.statusCode}');
    }
    final decoded = jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
    final raw = (decoded['articles'] as List<dynamic>? ?? []);
    return raw
        .whereType<Map<String, dynamic>>()
        .map(Article.fromJson)
        .toList(growable: false);
  }
}
