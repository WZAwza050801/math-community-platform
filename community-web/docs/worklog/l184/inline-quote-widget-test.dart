import 'dart:convert';
import 'dart:io';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final fixtures = jsonDecode(File('fixtures.json').readAsStringSync()) as Map<String, dynamic>;
  final bundle = DemoBundle.loadFile('assets/demo.json');
  for (final width in [390.0, 1100.0]) {
    for (final role in ['guest', 'author']) {
      testWidgets('inline floor quotes $role at $width', (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = Size(width, 844);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        final payload = fixtures[role] as Map<String, dynamic>;
        final requests = <String>[];
        final api = CommunityApi(origin: 'http://fixture', send: (method, path, json, token) async {
          requests.add(path);
          return payload;
        });
        await tester.pumpWidget(CommunityScope(bundle: bundle, api: api,
          child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(
            bundle: bundle, topicId: 102, postNumber: 12, api: api))));
        await tester.pumpAndSettle();
        final floor = find.byKey(const Key('thread-post-12'));
        await tester.scrollUntilVisible(floor, 350,
          scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
        await tester.pumpAndSettle();
        expect(find.descendant(of: floor, matching: find.textContaining('打开：引用')), findsWidgets);
        expect(find.descendant(of: floor, matching: find.textContaining('第 2 楼', findRichText: true)), findsWidgets);
        expect(find.descendant(of: floor, matching: find.textContaining('第 3 楼', findRichText: true)), findsWidgets);
        final secret = find.descendant(of: floor, matching: find.textContaining('BROWSER-SECRET-QUOTE', findRichText: true));
        expect(secret, role == 'guest' ? findsNothing : findsWidgets);
        final open = find.descendant(of: floor, matching: find.textContaining('打开：引用')).first;
        await tester.ensureVisible(open);
        await tester.tap(open);
        await tester.pumpAndSettle();
        expect(requests, contains('/api/v1/discussions/102?postNumber=2'));
        expect(tester.takeException(), isNull);
      });
    }
  }
}
