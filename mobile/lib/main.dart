import 'package:flutter/material.dart';
import 'screens/home_screen.dart';

void main() {
  runApp(const KiDailyApp());
}

class KiDailyApp extends StatefulWidget {
  const KiDailyApp({super.key});

  @override
  State<KiDailyApp> createState() => _KiDailyAppState();
}

class _KiDailyAppState extends State<KiDailyApp> {
  ThemeMode _themeMode = ThemeMode.system;

  void _toggleTheme() {
    setState(() {
      _themeMode = _themeMode == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark;
    });
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Ki Business Daily',
      debugShowCheckedModeBanner: false,
      themeMode: _themeMode,
      theme: ThemeData(
        useMaterial3: true,
        colorSchemeSeed: const Color(0xFF7A1F1F),
        scaffoldBackgroundColor: const Color(0xFFF7F3E9),
      ),
      darkTheme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.dark,
        colorSchemeSeed: const Color(0xFFE0847A),
        scaffoldBackgroundColor: const Color(0xFF18160F),
      ),
      home: HomeScreen(onToggleTheme: _toggleTheme),
    );
  }
}
