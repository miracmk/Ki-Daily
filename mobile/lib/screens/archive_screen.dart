import 'package:flutter/material.dart';
import '../services/api_service.dart';

class ArchiveScreen extends StatefulWidget {
  final void Function(int issue) onSelectIssue;

  const ArchiveScreen({super.key, required this.onSelectIssue});

  @override
  State<ArchiveScreen> createState() => _ArchiveScreenState();
}

class _ArchiveScreenState extends State<ArchiveScreen> {
  final ApiService _api = ApiService();
  late Future<List<EditionSummary>> _future;

  @override
  void initState() {
    super.initState();
    _future = _api.fetchArchiveIndex();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Geçmiş Sayılar Arşivi')),
      body: SafeArea(
        child: FutureBuilder<List<EditionSummary>>(
          future: _future,
          builder: (context, snap) {
            if (snap.connectionState == ConnectionState.waiting) {
              return const Center(child: CircularProgressIndicator());
            }
            if (snap.hasError) {
              return Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text('Arşiv yüklenemedi: ${snap.error}'),
                    const SizedBox(height: 12),
                    FilledButton(
                      onPressed: () => setState(() => _future = _api.fetchArchiveIndex()),
                      child: const Text('Tekrar Dene'),
                    ),
                  ],
                ),
              );
            }
            final items = snap.data ?? [];
            return ListView.separated(
              padding: const EdgeInsets.all(16),
              itemCount: items.length,
              separatorBuilder: (_, __) => const Divider(height: 1),
              itemBuilder: (context, i) {
                final ed = items[i];
                return ListTile(
                  title: Text('Sayı ${ed.issue} — ${ed.dateDisplay}',
                      style: const TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: Text('${ed.weekdayTr} · ${ed.articleCount} haber'),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () {
                    widget.onSelectIssue(ed.issue);
                    Navigator.of(context).pop();
                  },
                );
              },
            );
          },
        ),
      ),
    );
  }
}
