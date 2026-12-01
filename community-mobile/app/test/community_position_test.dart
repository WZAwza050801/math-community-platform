import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
  Map<String, dynamic> topic(int id) => {
    'id': id, 'title': '合成讨论 $id', 'communitySlug': 'number-theory', 'replyCount': 1,
  };
  Map<String, dynamic> page(List<Map<String, dynamic>> items, {List<Map<String, dynamic>>? pinned, String? cursor}) => {
    'slug': 'number-theory', 'name': '数论', 'description': '合成专题', 'topicsState': 'ok',
    'sort': 'activity', 'pinned': pinned ?? [topic(101)], 'items': items, 'nextCursor': cursor,
  };
  final index = {'groups': [{'name': '分类', 'communities': [{'name': '数论', 'slug': 'number-theory'}]}]};

  Future<void> openCommunity(WidgetTester tester, CommunityApi api) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('社区')); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('community-number-theory'))); await tester.pumpAndSettle();
  }

  testWidgets('topic kinds are shown without guessing old records and disappear on withdrawal', (tester) async {
    var withdrawn = false;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') {
        if (withdrawn) throw ApiException(404, '专题已撤下');
        return page([{...topic(102), 'topicKind': 'new_question'}, {...topic(103), 'topicKind': 'future_kind'}, topic(104)],
          pinned: [{...topic(101), 'topicKind': 'proof_attempt'}]);
      }
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    expect((tester.widget<ListTile>(find.byKey(const Key('community-topic-101'))).subtitle as Text).data, contains('证明尝试'));
    expect((tester.widget<ListTile>(find.byKey(const Key('community-topic-102'))).subtitle as Text).data, contains('新问题'));
    expect((tester.widget<ListTile>(find.byKey(const Key('community-topic-103'))).subtitle as Text).data, contains('类型未识别'));
    expect((tester.widget<ListTile>(find.byKey(const Key('community-topic-104'))).subtitle as Text).data, isNot(contains('类型')));
    withdrawn = true;
    await (tester.state(find.byType(CommunityPage)) as dynamic).reload(); await tester.pumpAndSettle();
    expect(find.textContaining('证明尝试'), findsNothing);
    expect(find.textContaining('新问题'), findsNothing);
  });

  testWidgets('back to top resets the community position after process restoration', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([for (var i = 102; i < 135; i++) topic(i)], pinned: []);
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    expect(find.byKey(const Key('community-back-to-top')), findsNothing);
    final scrollable = find.descendant(of: find.byType(CommunityPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('community-topic-124')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-back-to-top')), findsOneWidget);
    await tester.tap(find.byKey(const Key('community-back-to-top'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-back-to-top')), findsNothing);
    expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
    expect(tester.getRect(find.byKey(const Key('community-topic-102')))
        .overlaps(tester.getRect(find.byKey(const Key('community-topic-list')))), isTrue);
    await tester.restartAndRestore(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-back-to-top')), findsNothing);
    expect(tester.getRect(find.byKey(const Key('community-topic-102')))
        .overlaps(tester.getRect(find.byKey(const Key('community-topic-list')))), isTrue);
  });

  testWidgets('process restoration rechecks pages and restores the visible topic', (tester) async {
    var reads = 0;
    int? anchorId;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') {
        reads++;
        return page([topic(102), topic(103)], cursor: 'next');
      }
      if (path == '/api/v1/communities/number-theory?cursor=next') {
        return page([for (var i = 104; i < 128; i++) if (reads == 1 || i != anchorId) topic(i),
          if (reads > 1 && anchorId != null) topic(anchorId)], pinned: []);
      }
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(CommunityPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('community-topic-121')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    await tester.drag(scrollable, const Offset(0, -45)); await tester.pumpAndSettle();
    final viewport = tester.getRect(find.byKey(const Key('community-topic-list')));
    final visible = <int>[];
    for (var id = 101; id < 128; id++) {
      final row = find.byKey(Key('community-topic-$id'));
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
    final anchor = find.byKey(Key('community-topic-$anchorId'));
    expect(anchor, findsOneWidget);
    expect(tester.getRect(anchor).overlaps(tester.getRect(find.byKey(const Key('community-topic-list')))), isTrue);
  });

  testWidgets('resuming rechecks pages and restores the first visible topic', (tester) async {
    var reads = 0;
    int? anchorId;
    final delayed = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') {
        reads++;
        if (reads == 2) return delayed.future;
        return page([topic(102), topic(103)], cursor: 'next');
      }
      if (path == '/api/v1/communities/number-theory?cursor=next') {
        return page([for (var i = 104; i < 128; i++) if (reads == 1 || i != anchorId) topic(i),
          if (reads > 1 && anchorId != null) topic(anchorId)], pinned: []);
      }
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(CommunityPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('community-topic-121')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    final viewport = tester.getRect(find.byKey(const Key('community-topic-list')));
    final visible = <int>[];
    for (var id = 101; id < 128; id++) {
      final row = find.byKey(Key('community-topic-$id'));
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
    delayed.complete(page([topic(102), topic(103)], cursor: 'next'));
    await tester.pumpAndSettle();
    expect(reads, 3);
    final anchor = find.byKey(Key('community-topic-$anchorId'));
    expect(anchor, findsOneWidget);
    expect(tester.getRect(anchor).overlaps(tester.getRect(find.byKey(const Key('community-topic-list')))), isTrue);
  });

  testWidgets('return rechecks reordered pages and restores the first visible topic', (tester) async {
    var reads = 0;
    int? anchorId;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') {
        reads++;
        return page([for (var i = 102; i < 104; i++) topic(i)], cursor: 'next');
      }
      if (path == '/api/v1/communities/number-theory?cursor=next') {
        return page([for (var i = 104; i < 128; i++) if (reads == 1 || i != anchorId) topic(i),
          if (reads > 1 && anchorId != null) topic(anchorId)], pinned: reads > 1 ? [] : null);
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(CommunityPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('community-topic-121')), 180, scrollable: scrollable);
    await tester.pumpAndSettle();
    final viewport = tester.getRect(find.byKey(const Key('community-topic-list')));
    final visible = <int>[];
    for (var id = 101; id < 128; id++) {
      final row = find.byKey(Key('community-topic-$id'));
      if (row.evaluate().isNotEmpty && tester.getRect(row).overlaps(viewport)) visible.add(id);
    }
    expect(visible.length, greaterThan(1));
    anchorId = visible.first;
    final clicked = visible[visible.length ~/ 2];
    await tester.tap(find.byKey(Key('community-topic-$clicked'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(reads, 2);
    final anchor = find.byKey(Key('community-topic-$anchorId'));
    expect(anchor, findsOneWidget);
    expect(tester.getRect(anchor).overlaps(tester.getRect(find.byKey(const Key('community-topic-list')))), isTrue);
    await tester.drag(scrollable, const Offset(0, 5000)); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-101')), findsNothing);
  });

  testWidgets('withdrawn position shows a warning rather than another topic as the original', (tester) async {
    var visible = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([topic(visible ? 102 : 103)], pinned: []);
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-topic-102'))); await tester.pumpAndSettle();
    visible = false;
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsOneWidget);
  });

  testWidgets('restoring an open discussion rechecks a withdrawn parent position on return', (tester) async {
    var visible = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([topic(visible ? 102 : 103)], pinned: []);
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-topic-102'))); await tester.pumpAndSettle();
    visible = false;
    await tester.restartAndRestore(); await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsOneWidget);
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsOneWidget);
  });

  testWidgets('restored community position is discarded when the server changes', (tester) async {
    final first = CommunityApi(origin: 'http://first', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([topic(102)], pinned: []);
      throw ApiException(404, '没有这个公开内容。');
    });
    final second = CommunityApi(origin: 'http://second', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([topic(103)], pinned: []);
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, first);
    await tester.tap(find.byKey(const Key('community-topic-102'))); await tester.pumpAndSettle();
    final snapshot = await tester.getRestorationData();
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: second));
    await tester.restoreFrom(snapshot); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsNothing);
  });

  testWidgets('process restoration retains community sorting', (tester) async {
    var newReads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([topic(102)], pinned: []);
      if (path == '/api/v1/communities/number-theory?sort=new') {
        newReads++;
        return {...page([topic(103)], pinned: []), 'sort': 'new'};
      }
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pumpAndSettle();
    await tester.restartAndRestore(); await tester.pumpAndSettle();
    expect(tester.widget<ChoiceChip>(find.byKey(const Key('community-sort-new'))).selected, isTrue);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
    expect(newReads, greaterThanOrEqualTo(2));
  });

  testWidgets('resuming after a topic is withdrawn shows only current topics', (tester) async {
    var visible = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([topic(visible ? 102 : 103)], pinned: []);
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    visible = false;
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsOneWidget);
  });

  for (final expired in [false, true]) {
    testWidgets(expired ? 'expired snapshot clears rechecked topics' : 'temporary replay failure keeps fresh topics and retry', (tester) async {
      var reads = 0;
      final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
        if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
        if (path == '/api/v1/communities') return index;
        if (path == '/api/v1/communities/number-theory') {
          reads++;
          return page([topic(102), topic(103)], cursor: 'next');
        }
        if (path == '/api/v1/communities/number-theory?cursor=next') {
          if (reads > 1) {
            if (expired) throw ApiException(409, '专题快照已失效', code: 'snapshot_expired');
            throw ApiException(500, '暂时不可用');
          }
          return page([for (var i = 104; i < 128; i++) topic(i)]);
        }
        if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
        throw ApiException(404, '没有这个公开内容。');
      });
      await openCommunity(tester, api);
      await tester.ensureVisible(find.byKey(const Key('community-load-more')));
      await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
      final scrollable = find.descendant(of: find.byType(CommunityPage), matching: find.byType(Scrollable)).first;
      await tester.scrollUntilVisible(find.byKey(const Key('community-topic-121')), 180, scrollable: scrollable);
      await tester.tap(find.byKey(const Key('community-topic-121'))); await tester.pumpAndSettle();
      Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
      expect(find.byKey(const Key('community-topic-121')), findsNothing);
      if (expired) {
        expect(find.textContaining('专题快照已失效'), findsOneWidget);
        expect(find.byKey(const Key('community-topic-102')), findsNothing);
      } else {
        expect(find.textContaining('无法恢复上次阅读位置'), findsOneWidget);
        expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
        expect(find.byKey(const Key('community-load-more')), findsOneWidget);
      }
    });
  }

  testWidgets('a cancelled return never requests a later page from the old sort', (tester) async {
    var reads = 0;
    var oldPageReads = 0;
    final delayed = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') {
        reads++;
        return reads == 1 ? page([topic(102), topic(103)], cursor: 'next') : delayed.future;
      }
      if (path == '/api/v1/communities/number-theory?cursor=next') {
        oldPageReads++;
        return page([for (var i = 104; i < 128; i++) topic(i)]);
      }
      if (path == '/api/v1/communities/number-theory?sort=new') {
        return {...page([topic(140)]), 'sort': 'new'};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(CommunityPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('community-topic-121')), 180, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('community-topic-121'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pump(const Duration(milliseconds: 400));
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pumpAndSettle();
    delayed.complete(page([topic(102), topic(103)], cursor: 'next')); await tester.pumpAndSettle();
    expect(oldPageReads, 1);
    expect(find.byKey(const Key('community-topic-140')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-121')), findsNothing);
  });

  testWidgets('a topic promoted to pinned retains its position', (tester) async {
    var reads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') {
        reads++;
        return reads == 1 ? page([topic(102)], pinned: []) : page([], pinned: [topic(102)]);
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-topic-102'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
    expect(find.text('置顶 · 1 条回复'), findsOneWidget);
    expect(find.textContaining('上次阅读位置已变化'), findsNothing);
  });

  testWidgets('return retains latest sort and its own page cursor', (tester) async {
    var newReads = 0;
    var newPageReads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index;
      if (path == '/api/v1/communities/number-theory') return page([topic(102)]);
      if (path == '/api/v1/communities/number-theory?sort=new') {
        newReads++;
        return {...page([topic(102), topic(103)], cursor: 'new-next'), 'sort': 'new'};
      }
      if (path == '/api/v1/communities/number-theory?sort=new&cursor=new-next') {
        newPageReads++;
        return {...page([for (var i = 104; i < 128; i++) topic(i)]), 'sort': 'new'};
      }
      if (path.startsWith('/api/v1/discussions/')) throw ApiException(404, '讨论已撤下。');
      throw ApiException(404, '没有这个公开内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    final scrollable = find.descendant(of: find.byType(CommunityPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('community-topic-121')), 180, scrollable: scrollable);
    await tester.tap(find.byKey(const Key('community-topic-121'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(tester.widget<ChoiceChip>(find.byKey(const Key('community-sort-new'))).selected, isTrue);
    expect(newReads, 2);
    expect(newPageReads, 2);
    expect(find.byKey(const Key('community-topic-121')), findsOneWidget);
  });

  testWidgets('changing server prevents the old community response from returning', (tester) async {
    final old = Completer<Map<String, dynamic>>();
    final first = CommunityApi(origin: 'http://first', send: (method, path, json, token) => old.future);
    final second = CommunityApi(origin: 'http://second', send: (method, path, json, token) async => page([topic(103)], pinned: []));
    Widget screen(CommunityApi api) => CommunityScope(bundle: bundle, api: api,
      child: MaterialApp(home: CommunityPage(bundle: bundle, slug: 'number-theory', name: '数论', empty: false, api: api)));
    await tester.pumpWidget(screen(first)); await tester.pump();
    await tester.pumpWidget(screen(second)); await tester.pumpAndSettle();
    old.complete(page([topic(102)], pinned: [])); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
  });
}
