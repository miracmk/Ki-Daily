import 'package:flutter/material.dart';
import '../models/edition.dart';
import '../services/api_service.dart';
import 'article_screen.dart';
import 'archive_screen.dart';
import 'notifications_screen.dart';

class HomeScreen extends StatefulWidget {
  final VoidCallback onToggleTheme;

  const HomeScreen({super.key, required this.onToggleTheme});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final ApiService _api = ApiService();
  late Future<Edition> _editionFuture;
  int? _selectedIssue;
  String? _selectedSection;
  String? _selectedTopic;
  String _query = '';
  bool _searching = false;
  bool _liveMode = false;

  @override
  void initState() {
    super.initState();
    _editionFuture = _loadFeed();
  }

  Future<Edition> _loadFeed() async {
    if (_liveMode) {
      final arts = await _api.fetchLiveFeed();
      return Edition(
        issue: 0,
        date: '',
        weekdayTr: 'Canlı Akış',
        dateDisplay: '30 Dakikada Bir Güncellenir',
        articles: arts,
      );
    }
    return _api.fetchEdition(_selectedIssue);
  }

  Future<void> _refresh() async {
    setState(() {
      _editionFuture = _loadFeed();
    });
  }

  List<Article> _applyFilters(List<Article> all) {
    final q = _query.trim().toLowerCase();
    return all.where((a) {
      if (_selectedSection != null && a.section != _selectedSection) return false;
      if (_selectedTopic != null && a.ilgiAlani != _selectedTopic) return false;
      if (q.isNotEmpty &&
          !a.headline.toLowerCase().contains(q) &&
          !a.ozet.toLowerCase().contains(q)) {
        return false;
      }
      return true;
    }).toList(growable: false);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: _searching
            ? TextField(
                autofocus: true,
                decoration: const InputDecoration(
                  hintText: 'Haber veya konu ara...',
                  border: InputBorder.none,
                ),
                onChanged: (v) => setState(() => _query = v),
              )
            : Text(
                _liveMode ? 'CANLI AKIŞ' : 'KI BUSINESS DAILY',
                style: const TextStyle(fontWeight: FontWeight.w900, letterSpacing: 0.5),
              ),
        actions: [
          IconButton(
            tooltip: _liveMode ? 'Sayı Görünümü' : 'Canlı Akış (30 dk)',
            icon: Icon(_liveMode ? Icons.newspaper : Icons.bolt, color: _liveMode ? const Color(0xFF7A1F1F) : null),
            onPressed: () => setState(() {
              _liveMode = !_liveMode;
              _selectedSection = null;
              _selectedTopic = null;
              _editionFuture = _loadFeed();
            }),
          ),
          IconButton(
            tooltip: _searching ? 'Aramayı Kapat' : 'Haber Ara',
            icon: Icon(_searching ? Icons.close : Icons.search),
            onPressed: () => setState(() {
              _searching = !_searching;
              if (!_searching) _query = '';
            }),
          ),
          IconButton(
            tooltip: 'Arşiv (Geçmiş Sayılar)',
            icon: const Icon(Icons.history),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => ArchiveScreen(
                  onSelectIssue: (issue) {
                    setState(() {
                      _liveMode = false;
                      _selectedIssue = issue;
                      _selectedSection = null;
                      _selectedTopic = null;
                      _editionFuture = _loadFeed();
                    });
                  },
                ),
              ),
            ),
          ),
          IconButton(
            tooltip: 'Bildirim Ayarları',
            icon: const Icon(Icons.notifications_outlined),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const NotificationsScreen()),
            ),
          ),
          IconButton(
            tooltip: 'Tema Değiştir',
            icon: const Icon(Icons.brightness_6_outlined),
            onPressed: widget.onToggleTheme,
          ),
        ],
      ),
      body: SafeArea(
        child: FutureBuilder<Edition>(
          future: _editionFuture,
          builder: (context, snapshot) {
            if (snapshot.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snapshot.hasError) {
              return Center(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.cloud_off, size: 48),
                      const SizedBox(height: 12),
                      Text('Bülten yüklenemedi: ${snapshot.error}', textAlign: TextAlign.center),
                      const SizedBox(height: 16),
                      FilledButton(onPressed: _refresh, child: const Text('Tekrar Dene')),
                    ],
                  ),
                ),
              );
            }
            final edition = snapshot.data!;
            final sections = edition.articles.map((a) => a.section).toSet().toList();
            final topics = edition.articles
                .map((a) => a.ilgiAlani)
                .whereType<String>()
                .where((t) => t.isNotEmpty)
                .toSet()
                .toList();
            final filtered = _applyFilters(edition.articles);

            return RefreshIndicator(
              onRefresh: _refresh,
              child: ListView.builder(
                padding: const EdgeInsets.all(16),
                itemCount: filtered.isEmpty ? 2 : filtered.length + 1,
                itemBuilder: (context, index) {
                  if (index == 0) {
                    return Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${edition.weekdayTr}, ${edition.dateDisplay} · Sayı ${edition.issue}',
                          style: theme.textTheme.labelMedium?.copyWith(fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(height: 10),
                        SizedBox(
                          height: 40,
                          child: ListView(
                            scrollDirection: Axis.horizontal,
                            children: [
                              Padding(
                                padding: const EdgeInsets.only(right: 8),
                                child: ChoiceChip(
                                  label: const Text('Tüm Bölgeler'),
                                  selected: _selectedSection == null,
                                  onSelected: (_) => setState(() => _selectedSection = null),
                                ),
                              ),
                              ...sections.map((sec) => Padding(
                                    padding: const EdgeInsets.only(right: 8),
                                    child: ChoiceChip(
                                      label: Text(sec),
                                      selected: _selectedSection == sec,
                                      onSelected: (_) => setState(() => _selectedSection = sec),
                                    ),
                                  )),
                            ],
                          ),
                        ),
                        if (topics.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          SizedBox(
                            height: 36,
                            child: ListView(
                              scrollDirection: Axis.horizontal,
                              children: [
                                Padding(
                                  padding: const EdgeInsets.only(right: 6),
                                  child: FilterChip(
                                    label: const Text('Tüm Konular'),
                                    selected: _selectedTopic == null,
                                    onSelected: (_) => setState(() => _selectedTopic = null),
                                  ),
                                ),
                                ...topics.map((t) => Padding(
                                      padding: const EdgeInsets.only(right: 6),
                                      child: FilterChip(
                                        label: Text(t),
                                        selected: _selectedTopic == t,
                                        onSelected: (_) => setState(() => _selectedTopic = _selectedTopic == t ? null : t),
                                      ),
                                    )),
                              ],
                            ),
                          ),
                        ],
                        const SizedBox(height: 14),
                      ],
                    );
                  }
                  if (filtered.isEmpty) {
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 48),
                      child: Column(
                        children: [
                          const Icon(Icons.filter_alt_off, size: 44),
                          const SizedBox(height: 12),
                          const Text('Seçili filtrelerle eşleşen haber bulunamadı.'),
                          const SizedBox(height: 12),
                          OutlinedButton(
                            onPressed: () => setState(() {
                              _selectedSection = null;
                              _selectedTopic = null;
                              _query = '';
                            }),
                            child: const Text('Filtreleri Temizle'),
                          ),
                        ],
                      ),
                    );
                  }
                  if (index == 1) {
                    final hero = filtered.first;
                    return _HeroCard(article: hero, onTap: () => _openArticle(hero));
                  }
                  final art = filtered[index - 1];
                  return _ArticleCard(article: art, onTap: () => _openArticle(art));
                },
              ),
            );
          },
        ),
      ),
    );
  }

  void _openArticle(Article art) {
    Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => ArticleScreen(article: art)),
    );
  }
}

class _ArticleCard extends StatelessWidget {
  final Article article;
  final VoidCallback onTap;

  const _ArticleCard({required this.article, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      article.headline,
                      style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800, height: 1.25),
                    ),
                    if (article.ozet.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Text(
                        article.ozet,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                    const SizedBox(height: 8),
                    Text(
                      '${article.section} · ${article.sourceName}',
                      style: theme.textTheme.labelSmall?.copyWith(color: theme.colorScheme.outline),
                    ),
                  ],
                ),
              ),
              if (article.imageUrl != null && article.imageUrl!.isNotEmpty) ...[
                const SizedBox(width: 12),
                ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Image.network(
                    article.imageUrl!,
                    width: 84,
                    height: 84,
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _HeroCard extends StatelessWidget {
  final Article article;
  final VoidCallback onTap;

  const _HeroCard({required this.article, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 16),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (article.imageUrl != null && article.imageUrl!.isNotEmpty)
              Image.network(
                article.imageUrl!,
                height: 200,
                width: double.infinity,
                fit: BoxFit.cover,
                errorBuilder: (_, __, ___) => const SizedBox.shrink(),
              ),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    color: const Color(0xFF7A1F1F),
                    child: Text(
                      'GÜNÜN MANŞETİ · ${article.section.toUpperCase()}',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 10,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  Text(
                    article.headline,
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontWeight: FontWeight.w900,
                        ),
                  ),
                  if (article.ozet.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(article.ozet, style: Theme.of(context).textTheme.bodyMedium),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
