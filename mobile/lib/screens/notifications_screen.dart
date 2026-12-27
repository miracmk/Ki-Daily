import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

class NotificationsScreen extends StatefulWidget {
  const NotificationsScreen({super.key});

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  static const List<MapEntry<String, String>> _bolgeler = [
    MapEntry('TR', 'Türkiye'),
    MapEntry('USA', 'Amerika'),
    MapEntry('UK', 'İngiltere'),
    MapEntry('EU', 'Avrupa Birliği'),
    MapEntry('DE', 'Almanya'),
    MapEntry('FR', 'Fransa'),
    MapEntry('MNE', 'Karadağ'),
    MapEntry('RS', 'Sırbistan'),
    MapEntry('RU', 'Rusya'),
    MapEntry('ASIA', 'Asya'),
    MapEntry('UAE_MENA', 'BAE / MENA'),
    MapEntry('LATAM', 'Güney Amerika'),
  ];

  static const List<String> _konular = [
    'Ekonomi/Finans',
    'Teknoloji',
    'E-Ticaret',
    'Hukuk/Adliye',
    'Startup/Girişimcilik',
    'Finans/Kripto Para/Borsa',
    'Dünya/Dış Haberler',
    'Siyaset/Politika',
    'Çevre/İklim',
    'Savunma Sanayi/Askeri',
  ];

  bool _enabled = true;
  Set<String> _selectedBolgeler = {};
  Set<String> _selectedKonular = {};
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadPrefs();
  }

  Future<void> _loadPrefs() async {
    final prefs = await SharedPreferences.getInstance();
    setState(() {
      _enabled = prefs.getBool('push_enabled') ?? true;
      _selectedBolgeler = (prefs.getStringList('push_bolgeler') ?? []).toSet();
      _selectedKonular = (prefs.getStringList('push_konular') ?? []).toSet();
      _loading = false;
    });
  }

  Future<void> _savePrefs() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool('push_enabled', _enabled);
    await prefs.setStringList('push_bolgeler', _selectedBolgeler.toList());
    await prefs.setStringList('push_konular', _selectedKonular.toList());
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Bildirim tercihleri kaydedildi')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Son Dakika Bildirimleri')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : SafeArea(
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  SwitchListTile(
                    title: const Text('Son Dakika & Yeni Sayı Bildirimleri'),
                    subtitle: const Text('Seçili bölge ve konulardan anlık bildirim al'),
                    value: _enabled,
                    onChanged: (v) => setState(() => _enabled = v),
                  ),
                  const Divider(height: 24),
                  const Text('Bölgeler (boş bırakılırsa tümü)', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 4,
                    children: _bolgeler.map((entry) {
                      final selected = _selectedBolgeler.contains(entry.key);
                      return FilterChip(
                        label: Text(entry.value),
                        selected: selected,
                        onSelected: (on) {
                          setState(() {
                            if (on) {
                              _selectedBolgeler.add(entry.key);
                            } else {
                              _selectedBolgeler.remove(entry.key);
                            }
                          });
                        },
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 20),
                  const Text('Konular (boş bırakılırsa tümü)', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 4,
                    children: _konular.map((topic) {
                      final selected = _selectedKonular.contains(topic);
                      return FilterChip(
                        label: Text(topic),
                        selected: selected,
                        onSelected: (on) {
                          setState(() {
                            if (on) {
                              _selectedKonular.add(topic);
                            } else {
                              _selectedKonular.remove(topic);
                            }
                          });
                        },
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 24),
                  FilledButton(
                    onPressed: _savePrefs,
                    child: const Text('Tercihleri Kaydet'),
                  ),
                ],
              ),
            ),
    );
  }
}
