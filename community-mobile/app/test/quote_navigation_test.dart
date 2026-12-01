import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  late DemoBundle bundle;
  setUp(() => bundle = DemoBundle.loadFile('../contracts/v1/demo.json'));

  Map<String, dynamic> discussion(String state) {
    final data = Map<String, dynamic>.from(bundle.discussion(102)!);
    data['posts'] = [
      {'postId': 12, 'topicId': 102, 'postNumber': 12,
       'author': {'handle': 'lin-an', 'nickname': '林安'},
       'sourceMarkdown': '回应正文', 'quoteRef': {'state': state, 'topicId': 101,
         'postNumber': 2, 'excerpt': state == 'visible' ? '公开摘录' : '不得显示'}}
    ];
    data['targetPostNumber'] = 12;
    data['targetState'] = 'visible';
    return data;
  }

  testWidgets('visible quote opens its original floor', (tester) async {
    final calls = <String>[];
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      calls.add(path);
      return discussion('visible');
    });
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 12, api: api))));
    await tester.pumpAndSettle();
    final quote = find.byKey(const Key('quote-12'));
    await tester.scrollUntilVisible(quote, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(quote);
    await tester.pumpAndSettle();
    expect(find.text('公开摘录'), findsOneWidget);
    await tester.tap(quote);
    await tester.pumpAndSettle();
    expect(calls, contains('/api/v1/discussions/101?postNumber=2'));
  });

  testWidgets('corrected floor shows the server correction count', (tester) async {
    final data = discussion('visible');
    (data['posts'] as List).first['correctionCount'] = 2;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async => data);
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 12, api: api))));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('quote-12')), 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    expect(find.text('已更正 2 次'), findsOneWidget);
  });

  testWidgets('withdrawn quote does not show stale excerpt or link', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async => discussion('withdrawn'));
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 12, api: api))));
    await tester.pumpAndSettle();
    final quote = find.byKey(const Key('quote-unavailable-12'));
    await tester.scrollUntilVisible(quote, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    expect(find.text('引用来源已撤下或不可用'), findsOneWidget);
    expect(find.text('不得显示'), findsNothing);
    expect(find.byKey(const Key('quote-12')), findsNothing);
  });

  testWidgets('changed quote hides stale excerpt and opens the source', (tester) async {
    final calls = <String>[];
    final data = discussion('visible');
    (data['posts'] as List).first['quoteRef']['sourceChanged'] = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      calls.add(path);
      return data;
    });
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 12, api: api))));
    await tester.pumpAndSettle();
    final quote = find.byKey(const Key('quote-12'));
    await tester.scrollUntilVisible(quote, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(quote);
    await tester.pumpAndSettle();
    expect(find.text('原楼内容已变化，请查看原楼'), findsOneWidget);
    expect(find.text('公开摘录'), findsNothing);
    await tester.tap(quote);
    await tester.pumpAndSettle();
    expect(calls, contains('/api/v1/discussions/101?postNumber=2'));
  });

  testWidgets('unverified legacy quote hides excerpt and opens the source', (tester) async {
    final calls = <String>[];
    final data = discussion('visible');
    (data['posts'] as List).first['quoteRef']['sourceUnverified'] = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      calls.add(path);
      return data;
    });
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 12, api: api))));
    await tester.pumpAndSettle();
    final quote = find.byKey(const Key('quote-12'));
    await tester.scrollUntilVisible(quote, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(quote);
    await tester.pumpAndSettle();
    expect(find.text('原引用版本无法核对，请查看原楼'), findsOneWidget);
    expect(find.text('公开摘录'), findsNothing);
    await tester.tap(quote);
    await tester.pumpAndSettle();
    expect(calls, contains('/api/v1/discussions/101?postNumber=2'));
  });

  testWidgets('unknown quote state does not expose an excerpt', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async => discussion('unknown'));
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(restorationScopeId: 'root', home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 12, api: api))));
    await tester.pumpAndSettle();
    final quote = find.byKey(const Key('quote-unavailable-12'));
    await tester.scrollUntilVisible(quote, 400, scrollable: find.descendant(of: find.byType(ListView).first, matching: find.byType(Scrollable)).first);
    expect(find.text('不得显示'), findsNothing);
    expect(find.byKey(const Key('quote-12')), findsNothing);
  });
}
