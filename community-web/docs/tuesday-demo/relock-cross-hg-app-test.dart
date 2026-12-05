import 'dart:async';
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
  for (final stage in ['unreplied', 'pending', 'approved', 'withdrawn', 'restored']) {
    final payload = fixtures[stage] as Map<String, dynamic>;
    final post = (payload['posts'] as List).single as Map<String, dynamic>;
    final visible = stage == 'approved' || stage == 'restored';
    test('v6 attachment filter $stage', () {
      final attachments = publicAttachments(post['attachments']);
      expect(attachments.map((item) => item.name).toList(), visible ? ['small.png'] : <String>[]);
    });
    for (final width in [390.0, 1100.0]) {
      testWidgets('v6 read $stage at $width', (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = Size(width, 844);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        final api = CommunityApi(origin: 'http://fixture', send: (method, path, json, token) async => payload);
        await tester.pumpWidget(CommunityScope(
          bundle: bundle,
          api: api,
          child: MaterialApp(
            restorationScopeId: 'root',
            home: DiscussionPage(bundle: bundle, topicId: 105, postNumber: 1, api: api),
          ),
        ));
        await tester.pumpAndSettle();
        final floor = find.byKey(const Key('post-1'));
        await tester.scrollUntilVisible(
          floor,
          350,
          scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first,
        );
        await tester.pumpAndSettle();
        expect(find.textContaining('圆规猫挥手打招呼', findRichText: true), findsWidgets);
        expect(find.textContaining(r'$100', findRichText: true), findsWidgets);
        expect(find.byKey(const Key('math-inline-0')), findsWidgets);
        expect(find.byKey(const Key('math-display-0')), findsWidgets);
        expect(find.textContaining('HG-SECRET-MARKER', findRichText: true), visible ? findsWidgets : findsNothing);
        expect(tester.takeException(), isNull);
      });
    }
  }

  for (final width in [390.0, 1100.0]) {
    testWidgets('same page clears revoked content on resume at $width', (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = Size(width, 844);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final withheldResponse = Completer<Map<String, dynamic>>();
      var calls = 0;
      final api = CommunityApi(origin: 'http://fixture', send: (method, path, json, token) {
        calls++;
        if (calls == 1) return Future.value(fixtures['approved'] as Map<String, dynamic>);
        return withheldResponse.future;
      });
      await tester.pumpWidget(CommunityScope(
        bundle: bundle,
        api: api,
        child: MaterialApp(
          restorationScopeId: 'root',
          home: DiscussionPage(bundle: bundle, topicId: 105, postNumber: 1, api: api),
        ),
      ));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.byKey(const Key('post-1')),
        350,
        scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first,
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('HG-SECRET-MARKER', findRichText: true), findsWidgets);

      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pump();
      expect(calls, 2);
      expect(find.textContaining('HG-SECRET-MARKER', findRichText: true), findsNothing);
      withheldResponse.complete(fixtures['withdrawn'] as Map<String, dynamic>);
      await tester.pumpAndSettle();
      expect(find.textContaining('HG-SECRET-MARKER', findRichText: true), findsNothing);
      expect(tester.takeException(), isNull);
    });
  }
}
