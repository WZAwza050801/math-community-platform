import 'dart:convert';
import 'dart:io';

import 'package:community_app/attachments.dart';
import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final fixture = jsonDecode(File('attachment-fixture.json').readAsStringSync()) as Map<String, dynamic>;
  final data = fixture['discussion'] as Map<String, dynamic>;
  final ids = List<String>.from(fixture['ids'] as List);
  final number = fixture['postNumber'] as int;
  final bundle = DemoBundle.loadFile('assets/demo.json');

  testWidgets('current app limits attachment visibility despite the API containing all three', (tester) async {
    final post = (data['posts'] as List).single as Map<String, dynamic>;
    expect((post['attachments'] as List).length, 3);
    final accepted = publicAttachments(post['attachments']);
    expect(accepted.map((item) => item.name), ['small.png']);
    final api = CommunityApi(origin: 'http://fixture', send: (method, path, json, token) async => data);
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api,
      child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(
        bundle: bundle, topicId: 102, postNumber: number, api: api))));
    await tester.pumpAndSettle();
    final small = find.byKey(Key('attachment-${ids[0]}'));
    await tester.scrollUntilVisible(small, 350,
      scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    expect(small, findsOneWidget);
    expect(find.byKey(Key('attachment-${ids[1]}')), findsNothing);
    expect(find.byKey(Key('attachment-${ids[2]}')), findsNothing);
    expect(tester.takeException(), isNull);
  });
}
