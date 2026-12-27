import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';
import '../models/edition.dart';

class ArticleScreen extends StatelessWidget {
  final Article article;

  const ArticleScreen({super.key, required this.article});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(article.section),
        actions: [
          IconButton(
            tooltip: 'Bağlantıyı Kopyala / Paylaş',
            icon: const Icon(Icons.share_outlined),
            onPressed: () async {
              final shareUrl = article.url.isNotEmpty
                  ? article.url
                  : 'https://daily.kibusiness.co/';
              await Clipboard.setData(
                ClipboardData(text: '${article.headline}\n$shareUrl'),
              );
              if (context.mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Haber bağlantısı panoya kopyalandı')),
                );
              }
            },
          ),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (article.imageUrl != null && article.imageUrl!.isNotEmpty)
                ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Image.network(
                    article.imageUrl!,
                    height: 220,
                    width: double.infinity,
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                  ),
                ),
              const SizedBox(height: 16),
              Text(
                article.headline,
                style: theme.textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.w800,
                  height: 1.25,
                ),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: [
                  Chip(label: Text(article.section)),
                  if (article.ilgiAlani != null) Chip(label: Text(article.ilgiAlani!)),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                'Kaynak: ${article.sourceName}',
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.outline),
              ),
              const Divider(height: 24),
              if (article.ozet.isNotEmpty)
                Text(
                  article.ozet,
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w600,
                    height: 1.45,
                  ),
                ),
              if (article.ozet.isNotEmpty) const SizedBox(height: 12),
              Text(
                article.detay.isNotEmpty ? article.detay : article.ozet,
                style: theme.textTheme.bodyLarge?.copyWith(height: 1.6),
              ),
              const SizedBox(height: 24),
              if (article.sourceUrl != null && article.sourceUrl!.isNotEmpty)
                FilledButton.icon(
                  onPressed: () async {
                    final uri = Uri.tryParse(article.sourceUrl!);
                    if (uri != null) {
                      await launchUrl(uri, mode: LaunchMode.externalApplication);
                    }
                  },
                  icon: const Icon(Icons.open_in_new),
                  label: const Text('Kaynağa Git'),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
