import 'dart:async';
import 'dart:io';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  late DemoBundle bundle;
  late Uint8List png;
  late Uint8List pdf;
  const channel = MethodChannel('community/attachments');
  setUp(() {
    bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    png = File('../../community-web/site_app/demo_attachments/synthetic-plot.png').readAsBytesSync();
    pdf = File('../../community-web/site_app/demo_attachments/synthetic-note.pdf').readAsBytesSync();
  });
  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(channel, null);
  });

  testWidgets('public image opens in the app and returns to its discussion', (tester) async {
    var reads = 0;
    final files = <String>[];
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      reads++;
      return bundle.discussion(102)!;
    }, fetchAttachment: (path, type) async { files.add(path); return png; });
    await tester.pumpWidget(MaterialApp(restorationScopeId: 'root',
        home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api)));
    await tester.pumpAndSettle();
    final button = find.byKey(const Key('attachment-demo-image-1'));
    await tester.scrollUntilVisible(button, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(files, ['/api/v1/attachments/demo-image-1/content']);
    expect(reads, greaterThanOrEqualTo(2));
    expect(find.byKey(const Key('attachment-preview-image')), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('attachment-demo-image-1')), findsOneWidget);
  });

  testWidgets('withdrawn attachment is not downloaded or opened', (tester) async {
    var reads = 0;
    var downloads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      reads++;
      final data = Map<String, dynamic>.from(bundle.discussion(102)!);
      if (reads > 1) {
        data['posts'] = (data['posts'] as List).map((p) {
          final post = Map<String, dynamic>.from(p as Map);
          if (post['postNumber'] == 3) post['attachments'] = [];
          return post;
        }).toList();
      }
      return data;
    }, fetchAttachment: (path, type) async { downloads++; return png; });
    await tester.pumpWidget(MaterialApp(restorationScopeId: 'root',
        home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api)));
    await tester.pumpAndSettle();
    final button = find.byKey(const Key('attachment-demo-image-1'));
    await tester.scrollUntilVisible(button, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(downloads, 0);
    expect(find.textContaining('附件已撤下'), findsOneWidget);
  });

  testWidgets('PDF opener failure keeps the reader in the discussion', (tester) async {
    var opens = 0;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(channel, (call) async {
      opens++;
      throw PlatformException(code: 'no_viewer');
    });
    final api = CommunityApi(origin: 'http://local',
        send: (method, path, json, token) async => bundle.discussion(102)!,
        fetchAttachment: (path, type) async => pdf);
    await tester.pumpWidget(MaterialApp(restorationScopeId: 'root',
        home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api)));
    await tester.pumpAndSettle();
    final button = find.byKey(const Key('attachment-demo-pdf-1'));
    await tester.scrollUntilVisible(button, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(opens, 1);
    expect(find.textContaining('无法打开'), findsOneWidget);
    expect(find.byType(DiscussionPage), findsOneWidget);
  });

  testWidgets('late response after leaving never opens an attachment', (tester) async {
    final pending = Completer<Uint8List>();
    final api = CommunityApi(origin: 'http://local',
        send: (method, path, json, token) async => bundle.discussion(102)!,
        fetchAttachment: (path, type) => pending.future);
    await tester.pumpWidget(MaterialApp(restorationScopeId: 'root',
        home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api)));
    await tester.pumpAndSettle();
    final button = find.byKey(const Key('attachment-demo-image-1'));
    await tester.scrollUntilVisible(button, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    await tester.tap(button);
    await tester.pump();
    await tester.pumpWidget(const MaterialApp(home: Text('离开讨论')));
    pending.complete(png);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('attachment-preview-image')), findsNothing);
  });
}
