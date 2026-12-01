import 'dart:convert';
import 'dart:io';

import 'package:community_app/attachments.dart';
import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final fixtures = jsonDecode(File('fixtures.json').readAsStringSync()) as Map<String, dynamic>;
  final bundle = DemoBundle.loadFile('assets/demo.json');
  for (final role in ['guest', 'pending', 'author', 'unlocked']) {
    final payload = fixtures[role] as Map<String, dynamic>;
    final post = (payload['posts'] as List).single as Map<String, dynamic>;
    final visible = role == 'author' || role == 'unlocked';
    test('attachment filter records old client limitation for $role', () {
      final attachments = publicAttachments(post['attachments']);
      expect(attachments.map((item) => item.name).toList(), visible ? ['small.png'] : <String>[]);
    });
    for (final width in [390.0, 1100.0]) {
      testWidgets('v6 mixed reading $role at $width', (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = Size(width, 844);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        final api = CommunityApi(origin: 'http://fixture', send: (method, path, json, token) async => payload);
        await tester.pumpWidget(CommunityScope(bundle: bundle, api: api,
          child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(
            bundle: bundle, topicId: 102, postNumber: 50, api: api))));
        await tester.pumpAndSettle();
        final floor = find.byKey(const Key('thread-post-50'));
        await tester.scrollUntilVisible(floor, 350,
          scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
        await tester.pumpAndSettle();
        expect(find.textContaining('圆规猫挥手打招呼', findRichText: true), findsWidgets);
        expect(find.textContaining(r'$100', findRichText: true), findsWidgets);
        expect(find.textContaining('中文列表第一项', findRichText: true), findsWidgets);
        expect(find.byKey(const Key('math-inline-0')), findsWidgets);
        expect(find.byKey(const Key('math-display-0')), findsWidgets);
        expect(find.text('复制链接：GitHub'), findsWidgets);
        expect(find.text('复制链接：B站视频 BV1GJ411x7h7 第 2 P'), findsWidgets);
        expect(find.textContaining('MOBILE-SECRET', findRichText: true), visible ? findsWidgets : findsNothing);
        expect(tester.takeException(), isNull);
      });
    }
  }
}
