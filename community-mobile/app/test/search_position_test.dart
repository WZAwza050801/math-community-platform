import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
  Map<String, dynamic> hit(int id) => {'kind': 'discussion', 'id': '$id', 'title': '合成讨论 $id'};

  testWidgets('back to top resets the search position after process restoration', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') return {'items': [for (var i = 100; i < 140; i++) hit(i)], 'nextCursor': null};
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('search-back-to-top')), findsNothing);
    final scrollable = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('hit-132')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('search-back-to-top')), findsOneWidget);
    await tester.tap(find.byKey(const Key('search-back-to-top'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('search-back-to-top')), findsNothing);
    expect(find.byKey(const Key('search-box')), findsOneWidget);
    await tester.restartAndRestore(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('search-back-to-top')), findsNothing);
    expect(tester.getRect(find.byKey(const Key('search-box'))).overlaps(tester.getRect(
      find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first)), isTrue);
    expect(tester.widget<TextField>(find.byKey(const Key('search-box'))).controller!.text, 'test');
  });

  testWidgets('process restoration rechecks pages and restores the visible search result', (tester) async {
    var reads = 0;
    int? anchorId;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        reads++;
        return {'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'};
      }
      if (path == '/api/v1/search?q=test&cursor=next') {
        return {'items': [for (var i = 120; i < 140; i++) if (reads == 1 || i != anchorId) hit(i),
          if (reads > 1 && anchorId != null) hit(anchorId)], 'nextCursor': null};
      }
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 400, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('hit-132')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    await tester.drag(scrollable, const Offset(0, -45)); await tester.pumpAndSettle();
    final viewport = tester.getRect(scrollable);
    final visible = <int>[];
    for (var id = 100; id < 140; id++) {
      final row = find.byKey(Key('hit-$id'));
      if (row.evaluate().isNotEmpty && tester.getRect(row).overlaps(viewport)) visible.add(id);
    }
    expect(visible, isNotEmpty);
    anchorId = visible.first;
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    await tester.pump();
    await tester.restartAndRestore();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(reads, greaterThanOrEqualTo(2));
    final restored = find.byKey(Key('hit-$anchorId'));
    expect(restored, findsOneWidget);
    expect(tester.getRect(restored).overlaps(tester.getRect(
      find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first)), isTrue);
  });

  testWidgets('resuming rechecks pages and restores the first visible search result', (tester) async {
    var reads = 0;
    int? anchorId;
    final delayed = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        reads++;
        if (reads == 2) return delayed.future;
        return {'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'};
      }
      if (path == '/api/v1/search?q=test&cursor=next') {
        return {'items': [for (var i = 120; i < 140; i++) if (reads == 1 || i != anchorId) hit(i),
          if (reads > 1 && anchorId != null) hit(anchorId)], 'nextCursor': null};
      }
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 400, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('hit-132')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    final viewport = tester.getRect(scrollable);
    final visible = <int>[];
    for (var id = 100; id < 140; id++) {
      final row = find.byKey(Key('hit-$id'));
      if (row.evaluate().isNotEmpty && tester.getRect(row).overlaps(viewport)) visible.add(id);
    }
    expect(visible, isNotEmpty);
    anchorId = visible.first;
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    delayed.complete({'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'});
    await tester.pumpAndSettle();
    expect(reads, 3);
    final anchor = find.byKey(Key('hit-$anchorId'));
    expect(anchor, findsOneWidget);
    expect(tester.getRect(anchor).overlaps(tester.getRect(scrollable)), isTrue);
  });

  testWidgets('return rechecks pages and restores the first visible result', (tester) async {
    var reads = 0;
    int? anchorId;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        reads++;
        return {'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'};
      }
      if (path == '/api/v1/search?q=test&cursor=next') {
        return {'items': [for (var i = 120; i < 140; i++) if (reads == 1 || i != anchorId) hit(i),
          if (reads > 1 && anchorId != null) hit(anchorId)], 'nextCursor': null};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 400, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('hit-132')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    final viewport = tester.getRect(scrollable);
    final visible = <int>[];
    for (var id = 100; id < 140; id++) {
      final row = find.byKey(Key('hit-$id'));
      if (row.evaluate().isNotEmpty && tester.getRect(row).overlaps(viewport)) visible.add(id);
    }
    expect(visible.length, greaterThan(1));
    final anchor = visible.first;
    anchorId = anchor;
    final clicked = visible[visible.length ~/ 2];
    await tester.tap(find.byKey(Key('hit-$clicked'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(reads, 2);
    final restored = find.byKey(Key('hit-$anchor'));
    expect(restored, findsOneWidget);
    expect(tester.getRect(restored).overlaps(tester.getRect(scrollable)), isTrue);
  });

  testWidgets('returning after withdrawal shows the new results and a position warning', (tester) async {
    var visible = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        return {'items': visible ? [hit(101)] : [hit(102)], 'nextCursor': null};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('hit-101'))); await tester.pumpAndSettle();
    visible = false;
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-101')), findsNothing);
    expect(find.byKey(const Key('hit-102')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsOneWidget);
  });

  testWidgets('restoring an open discussion rechecks withdrawn search results on return', (tester) async {
    var visible = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') return {'items': [hit(visible ? 101 : 102)], 'nextCursor': null};
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('hit-101'))); await tester.pumpAndSettle();
    visible = false;
    await tester.restartAndRestore(); await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsOneWidget);
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-101')), findsNothing);
    expect(find.byKey(const Key('hit-102')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsOneWidget);
  });

  testWidgets('restored search position is discarded when the server changes', (tester) async {
    final first = CommunityApi(origin: 'http://first', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') return {'items': [hit(101)], 'nextCursor': null};
      throw ApiException(404, '没有这个公开内容。');
    });
    final second = CommunityApi(origin: 'http://second', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') return {'items': [hit(102)], 'nextCursor': null};
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: first)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('hit-101'))); await tester.pumpAndSettle();
    final snapshot = await tester.getRestorationData();
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: second));
    await tester.restoreFrom(snapshot); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-101')), findsNothing);
    expect(find.byKey(const Key('hit-102')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsNothing);
  });

  testWidgets('resuming after withdrawal shows only current search results', (tester) async {
    var visible = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') return {'items': [hit(visible ? 101 : 102)], 'nextCursor': null};
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    visible = false;
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-101')), findsNothing);
    expect(find.byKey(const Key('hit-102')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsOneWidget);
  });

  testWidgets('failed later page preserves only newly checked results and offers retry', (tester) async {
    var reads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        reads++;
        return {'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'};
      }
      if (path == '/api/v1/search?q=test&cursor=next') {
        if (reads > 1) throw ApiException(503, '暂时不可用。');
        return {'items': [for (var i = 120; i < 140; i++) hit(i)], 'nextCursor': null};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 400, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('hit-132')), 180, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('hit-132'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-132')), findsNothing);
    await tester.scrollUntilVisible(find.byKey(const Key('search-message')), -400, scrollable: scrollable);
    expect(find.textContaining('无法恢复上次阅读位置'), findsOneWidget);
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 400, scrollable: scrollable);
    expect(find.byKey(const Key('load-more-search')), findsOneWidget);
  });

  testWidgets('a late return response cannot override a new scope', (tester) async {
    var reads = 0;
    final delayed = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        reads++;
        return reads == 1 ? {'items': [hit(101)], 'nextCursor': null} : delayed.future;
      }
      if (path == '/api/v1/search?q=test&scope=news') {
        return {'scope': 'news', 'items': [{'kind': 'news', 'id': 'new', 'title': '新新闻'}], 'nextCursor': null};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('hit-101'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('search-scope-news'))); await tester.pumpAndSettle();
    delayed.complete({'items': [hit(101)], 'nextCursor': null}); await tester.pumpAndSettle();
    expect(find.text('新新闻'), findsOneWidget);
    expect(find.byKey(const Key('hit-101')), findsNothing);
  });

  testWidgets('changing the server ignores the old search response', (tester) async {
    final delayed = Completer<Map<String, dynamic>>();
    final first = CommunityApi(origin: 'http://first', send: (method, path, json, token) => delayed.future);
    final second = CommunityApi(origin: 'http://second', send: (method, path, json, token) async =>
      {'items': [{'kind': 'news', 'id': 'new', 'title': '新服务结果'}], 'nextCursor': null});
    Widget screen(CommunityApi api) => CommunityScope(bundle: bundle, api: api,
      child: MaterialApp(home: SearchPage(bundle: bundle, api: api)));
    await tester.pumpWidget(screen(first)); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pump();
    await tester.pumpWidget(screen(second)); await tester.pumpAndSettle();
    delayed.complete({'items': [hit(101)], 'nextCursor': null}); await tester.pumpAndSettle();
    expect(find.text('新服务结果'), findsOneWidget);
    expect(find.byKey(const Key('hit-101')), findsNothing);
  });

  testWidgets('a cancelled return does not request a later old page', (tester) async {
    var reads = 0;
    var oldPageReads = 0;
    final delayed = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        reads++;
        return reads == 1 ? {'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'} : delayed.future;
      }
      if (path == '/api/v1/search?q=test&cursor=next') {
        oldPageReads++;
        return {'items': [for (var i = 120; i < 140; i++) hit(i)], 'nextCursor': null};
      }
      if (path == '/api/v1/search?q=test&scope=news') {
        return {'scope': 'news', 'items': [{'kind': 'news', 'id': 'new', 'title': '新新闻'}], 'nextCursor': null};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 400, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('hit-132')), 180, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('hit-132'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('search-scope-news')));
    await tester.tap(find.byKey(const Key('search-scope-news'))); await tester.pumpAndSettle();
    delayed.complete({'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'});
    await tester.pumpAndSettle();
    expect(oldPageReads, 1);
    expect(find.text('新新闻'), findsOneWidget);
  });

  testWidgets('an expired search cursor cannot be retried', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') return {'items': [hit(101)], 'nextCursor': 'expired'};
      throw ApiException(409, '刷新列表', code: 'snapshot_expired');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('load-more-search')));
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('load-more-search')), findsNothing);
    expect(find.textContaining('重新搜索'), findsOneWidget);
    expect(find.byKey(const Key('hit-101')), findsOneWidget);
  });

  testWidgets('an expired return cursor does not retain an unusable retry', (tester) async {
    var reads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/search?q=test') {
        reads++;
        return {'items': [for (var i = 100; i < 120; i++) hit(i)], 'nextCursor': 'next'};
      }
      if (path == '/api/v1/search?q=test&cursor=next') {
        if (reads > 1) throw ApiException(409, '刷新列表', code: 'snapshot_expired');
        return {'items': [for (var i = 120; i < 140; i++) hit(i)], 'nextCursor': null};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search'))); await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search'))); await tester.pumpAndSettle();
    tester.testTextInput.hide(); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 400, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('load-more-search'))); await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('hit-132')), 180, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('hit-132'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('search-message')), -400, scrollable: scrollable);
    expect(find.textContaining('重新搜索'), findsOneWidget);
    await tester.drag(scrollable, const Offset(0, -4000)); await tester.pumpAndSettle();
    expect(find.byKey(const Key('load-more-search')), findsNothing);
    expect(find.byKey(const Key('hit-132')), findsNothing);
  });
}
