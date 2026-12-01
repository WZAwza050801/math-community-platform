import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');

  testWidgets('scope changes cancel older searches and bind pagination and returns', (tester) async {
    final old = Completer<Map<String, dynamic>>();
    final paths = <String>[];
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      paths.add(path);
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') return old.future;
      if (path == '/api/v1/search?q=test&scope=discussion') { return {
        'query': 'test', 'scope': 'discussion', 'items': [
          {'kind': 'discussion', 'id': '101', 'title': '讨论'}
        ], 'nextCursor': 'cursor-1',
      }; }
      if (path == '/api/v1/search?q=test&scope=discussion&cursor=cursor-1') { return {
        'query': 'test', 'scope': 'discussion', 'items': [
          {'kind': 'discussion', 'id': '102', 'title': '下一条讨论'}
        ], 'nextCursor': null,
      }; }
      if (path == '/api/v1/discussions/101?postNumber=1') throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pump();
    await tester.tap(find.byKey(const Key('search-scope-discussion'))); await tester.pumpAndSettle();
    old.complete({'query': 'test', 'scope': 'all', 'items': [
      {'kind': 'problem', 'id': 'OLD', 'title': '旧问题'}
    ], 'nextCursor': null});
    await tester.pumpAndSettle();
    expect(find.text('旧问题'), findsNothing);
    expect(find.byKey(const Key('hit-101')), findsOneWidget);
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('load-more-search')));
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    expect(find.text('下一条讨论'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('hit-101')));
    await tester.tap(find.byKey(const Key('hit-101'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(tester.widget<ChoiceChip>(find.byKey(const Key('search-scope-discussion'))).selected, isTrue);
    expect(paths.where((path) => path == '/api/v1/search?q=test&scope=discussion').length, 2);
  });

  testWidgets('rejects a response from a different scope', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      return {'query': 'test', 'scope': 'all', 'items': [
        {'kind': 'discussion', 'id': '101', 'title': '不匹配的讨论'}
      ], 'nextCursor': null};
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('search-scope-problem'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    expect(find.text('不匹配的讨论'), findsNothing);
    expect(find.textContaining('搜索暂时不能使用'), findsOneWidget);
  });

  testWidgets('offline search keyboard and restoration retain the selected scope', (tester) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('search-scope-news'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), '数论');
    await tester.testTextInput.receiveAction(TextInputAction.search); await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-news-demo-01')), findsOneWidget);
    expect(find.byKey(const Key('hit-Q-A')), findsNothing);
    await tester.restartAndRestore(); await tester.pumpAndSettle();
    expect(tester.widget<ChoiceChip>(find.byKey(const Key('search-scope-news'))).selected, isTrue);
    expect(find.byKey(const Key('hit-news-demo-01')), findsOneWidget);
    expect(find.byKey(const Key('hit-Q-A')), findsNothing);
  });

  testWidgets('a malformed scoped response is an error rather than an empty result', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      return {'query': 'test', 'scope': 'news', 'items': null, 'nextCursor': null};
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('search-scope-news'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    expect(find.textContaining('搜索暂时不能使用'), findsOneWidget);
    expect(find.text('没有找到公开内容。'), findsNothing);
  });
}
