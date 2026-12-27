import 'package:flutter_test/flutter_test.dart';
import 'package:ki_daily_mobile/main.dart';

void main() {
  testWidgets('KiDailyApp renders masthead title', (WidgetTester tester) async {
    await tester.pumpWidget(const KiDailyApp());
    expect(find.text('KI BUSINESS DAILY'), findsOneWidget);
  });
}
