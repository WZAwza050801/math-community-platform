import 'dart:convert';
import 'dart:io';
import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final data = jsonDecode(File('live-v6-discussion.json').readAsStringSync()) as Map<String, dynamic>;
  final bundle = DemoBundle.loadFile('assets/demo.json');
  for (final width in [390.0,1100.0]) {
    testWidgets('v6 live synthetic quote returns to its original at $width', (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = Size(width,844);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final calls = <String>[];
      final api = CommunityApi(origin:'http://fixture',send:(method,path,json,token) async {
        calls.add(path); return data;
      });
      await tester.pumpWidget(CommunityScope(bundle:bundle,api:api,
        child:MaterialApp(restorationScopeId:'root',home:DiscussionPage(
          bundle:bundle,topicId:5,postNumber:2,api:api))));
      await tester.pumpAndSettle();
      final quote = find.byKey(const Key('quote-2'));
      await tester.scrollUntilVisible(quote,350,
        scrollable:find.descendant(of:find.byType(ListView).first,matching:find.byType(Scrollable)).first);
      await tester.ensureVisible(quote);
      await tester.pumpAndSettle();
      expect(quote,findsOneWidget);
      expect(find.textContaining('OP-000001'),findsNothing);
      await tester.tap(quote);
      await tester.pumpAndSettle();
      expect(calls,contains('/api/v1/discussions/5?postNumber=1'));
      expect(tester.takeException(),isNull);
    });
  }
}
