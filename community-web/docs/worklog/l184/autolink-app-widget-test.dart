import 'dart:convert';
import 'dart:io';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final payload = jsonDecode(File('autolink-fixture.json').readAsStringSync()) as Map<String, dynamic>;
  final post = (payload['posts'] as List).single as Map<String, dynamic>;
  final postNumber = post['postNumber'] as int;
  final bundle = DemoBundle.loadFile('assets/demo.json');
  const url = 'https://github.com/discourse/discourse';
  for (final width in [390.0, 1100.0]) {
    testWidgets('guest auto-link remains readable at $width', (tester) async {
      String? copied;
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
        if (call.method == 'Clipboard.setData') copied = (call.arguments as Map)['text'] as String?;
        return null;
      });
      addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = Size(width, 844);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final api = CommunityApi(origin: 'http://fixture', send: (method, path, json, token) async => payload);
      await tester.pumpWidget(CommunityScope(bundle: bundle, api: api,
        child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(
          bundle: bundle, topicId: 102, postNumber: postNumber, api: api))));
      await tester.pumpAndSettle();
      print('Widget loaded at $width');
      final floor = find.byKey(Key('thread-post-$postNumber'));
      await tester.scrollUntilVisible(floor, 350,
        scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
      await tester.pumpAndSettle();
      print('Floor visible at $width');
      expect(find.descendant(of: floor, matching: find.textContaining('$url ($url)', findRichText: true)), findsWidgets);
      expect(find.descendant(of: floor, matching: find.text('复制链接：$url')), findsOneWidget);
      expect(find.descendant(of: floor, matching: find.textContaining('/private-', findRichText: true)), findsNothing);
      expect(find.descendant(of: floor, matching: find.byKey(const Key('math-inline-0'))), findsOneWidget);
      final copy = find.descendant(of: floor, matching: find.text('复制链接：$url'));
      await tester.ensureVisible(copy);
      await tester.tap(copy);
      await tester.pump();
      expect(copied, url);
      expect(tester.takeException(), isNull);
    }, timeout: const Timeout(Duration(seconds: 45)));
  }
}
