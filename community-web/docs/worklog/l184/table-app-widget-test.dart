import 'dart:convert';
import 'dart:io';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final payload = jsonDecode(File('table-fixture.json').readAsStringSync()) as Map<String, dynamic>;
  final post = (payload['posts'] as List).single as Map<String, dynamic>;
  final postNumber = post['postNumber'] as int;
  final bundle = DemoBundle.loadFile('assets/demo.json');
  for (final width in [390.0, 1100.0]) {
    testWidgets('table row fallback stays readable at $width', (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = Size(width, 844);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final api = CommunityApi(origin: 'http://fixture', send: (method, path, json, token) async => payload);
      await tester.pumpWidget(CommunityScope(bundle: bundle, api: api,
        child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(
          bundle: bundle, topicId: 102, postNumber: postNumber, api: api))));
      await tester.pumpAndSettle();
      final floor = find.byKey(Key('thread-post-$postNumber'));
      await tester.scrollUntilVisible(floor, 350,
        scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
      await tester.pumpAndSettle();
      expect(find.descendant(of: floor, matching: find.textContaining('列0LongHeaderABCDEFG', findRichText: true)), findsWidgets);
      expect(find.descendant(of: floor, matching: find.textContaining('a|b', findRichText: true)), findsWidgets);
      expect(find.descendant(of: floor, matching: find.byKey(const Key('math-inline-0'))), findsOneWidget);
      expect(find.descendant(of: floor, matching: find.byKey(const Key('math-display-0'))), findsOneWidget);
      expect(find.descendant(of: floor, matching: find.textContaining('TABLE-BROWSER-SECRET', findRichText: true)), findsNothing);
      expect(tester.takeException(), isNull);
    });
  }
}
