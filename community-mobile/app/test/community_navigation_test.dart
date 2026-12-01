import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  late DemoBundle bundle;
  setUp(() => bundle = DemoBundle.loadFile('../contracts/v1/demo.json'));

  Map<String, dynamic> topic(int id, {String slug = 'number-theory'}) => {
    'id': id, 'title': '合成讨论 $id', 'communitySlug': slug, 'replyCount': 1,
  };
  Map<String, dynamic> page(List<Map<String, dynamic>> items, {String? cursor, String state = 'ok', String sort = 'activity'}) => {
    'slug': 'number-theory', 'name': '数论', 'description': '合成专题',
    'topicsState': state, 'sort': sort, 'pinned': [topic(101)], 'items': items, 'nextCursor': cursor,
    'empty': false,
  };
  Map<String, dynamic> index({bool visible = true}) => {'groups': visible ? [
    {'name': '分类', 'communities': [
      {'slug': 'number-theory', 'name': '数论', 'empty': false}
    ]}
  ] : []};

  Future<void> openCommunity(WidgetTester tester, CommunityApi api) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('社区'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('community-number-theory')));
    await tester.pumpAndSettle();
  }

  testWidgets('loads more discussions, deduplicates pinned and repeated items', (tester) async {
    final calls = <String>[];
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      calls.add(path);
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102)], cursor: 'next-1');
      if (path == '/api/v1/communities/number-theory?cursor=next-1') return page([topic(102), topic(103)]);
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    expect(find.byKey(const Key('community-topic-101')), findsOneWidget);
    expect(find.text('置顶 · 1 条回复'), findsOneWidget);
    expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.byKey(const Key('community-load-more')), findsNothing);
    expect(calls.where((path) => path.contains('cursor=next-1')).length, 1);
  });

  testWidgets('expired or withdrawn pagination clears old topics', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102)], cursor: 'next-1');
      if (path.contains('cursor=')) throw ApiException(409, '快照已失效', code: 'snapshot_expired');
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
    expect(find.textContaining('专题讨论已变化'), findsOneWidget);
  });

  testWidgets('pagination removes pinned topics that are no longer returned', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102)], cursor: 'next-1');
      if (path.contains('cursor=')) return {...page([topic(103)]), 'pinned': <Map<String, dynamic>>[]};
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    expect(find.byKey(const Key('community-topic-101')), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-101')), findsNothing);
    expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
  });

  testWidgets('a repeated cursor stops pagination without duplicating the topics', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102)], cursor: 'next-1');
      if (path.contains('cursor=')) return page([topic(102), topic(103)], cursor: 'next-1');
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.byKey(const Key('community-load-more')), findsNothing);
    expect(find.text('专题分页异常，请刷新。'), findsOneWidget);
  });

  testWidgets('an empty page with a cursor offers more results without claiming the community is empty', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') {
        return {...page([], cursor: 'next-1'), 'pinned': <Map<String, dynamic>>[]};
      }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    expect(find.text('这个专题还没有公开主题。'), findsNothing);
    expect(find.text('本页没有公开讨论，可继续加载。'), findsOneWidget);
    expect(find.byKey(const Key('community-load-more')), findsOneWidget);
  });

  testWidgets('unavailable forum is an error rather than an empty community', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') {
        return {...page([], state: 'unavailable'), 'pinned': <Map<String, dynamic>>[]};
      }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    expect(find.text('这个专题还没有公开主题。'), findsNothing);
    expect(find.text('专题讨论暂时不能核对，请稍后重试。'), findsOneWidget);
    expect(find.byKey(const Key('community-topic-101')), findsNothing);
  });

  testWidgets('a topic from a different community is rejected', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102, slug: 'other')]);
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    expect(find.text('专题暂时不能读取，请重试。'), findsOneWidget);
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
  });

  testWidgets('a late pagination result cannot override the page after returning', (tester) async {
    var detailReads = 0;
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') {
        detailReads++; return detailReads == 1 ? page([topic(102)], cursor: 'next-1') : page([topic(104)]);
      }
      if (path.contains('cursor=')) return pending.future;
      if (path == '/api/v1/discussions/102?postNumber=1') {
        final body = Map<String, dynamic>.from(bundle.discussion(102)!);
        body['targetPostNumber'] = 1; body['targetState'] = 'visible'; return body;
      }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('community-topic-102')));
    await tester.tap(find.byKey(const Key('community-topic-102'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    pending.complete(page([topic(103)])); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-104')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-103')), findsNothing);
  });

  testWidgets('returning from a discussion rechecks a withdrawn community', (tester) async {
    var withdrawn = false, detailReads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') {
        detailReads++; if (withdrawn) throw ApiException(404, '专题已撤下。');
        return page([topic(102)]);
      }
      if (path == '/api/v1/discussions/102?postNumber=1') {
        final body = Map<String, dynamic>.from(bundle.discussion(102)!);
        body['targetPostNumber'] = 1; body['targetState'] = 'visible'; return body;
      }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-topic-102'))); await tester.pumpAndSettle();
    withdrawn = true;
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(detailReads, 2); expect(find.text('专题已撤下。'), findsOneWidget);
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
  });

  testWidgets('returning to the directory removes a withdrawn community', (tester) async {
    var visible = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index(visible: visible);
      if (path == '/api/v1/communities/number-theory') return page([topic(102)]);
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api); visible = false;
    Navigator.of(tester.element(find.byType(CommunityPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsNothing);
    expect(find.text('暂时没有公开专题。'), findsOneWidget);
  });

  testWidgets('direction groups collapse and stay collapsed across tab changes and refresh', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      throw ApiException(404, '没有这个内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('社区')); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsOneWidget);
    await tester.tap(find.text('分类')); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsNothing);
    await tester.tap(find.byKey(const Key('reload-communities'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsNothing);
    await tester.tap(find.text('新闻')); await tester.pumpAndSettle();
    await tester.tap(find.text('社区')); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsNothing);
    await tester.tap(find.text('分类')); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsOneWidget);
  });

  testWidgets('fold state is isolated between different server origins', (tester) async {
    CommunityApi source(String origin) => CommunityApi(origin: origin, send: (method, path, json, token) async => index());
    final first = source('http://first'), second = source('http://second');
    Widget screen(CommunityApi api) => CommunityScope(bundle: bundle, api: api,
      child: MaterialApp(home: Scaffold(body: CommunityTab(bundle: bundle, api: api))));
    await tester.pumpWidget(screen(first)); await tester.pumpAndSettle();
    await tester.tap(find.text('分类')); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsNothing);
    await tester.pumpWidget(screen(second)); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-number-theory')), findsOneWidget);
  });

  testWidgets('returning from a topic keeps another direction collapsed', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') {
        return {'groups': [
          ...index()['groups'] as List,
          {'name': '几何', 'communities': [{'name': '拓扑', 'slug': 'topology'}]},
        ]};
      }
      if (path == '/api/v1/communities/number-theory') return page([topic(102)]);
      throw ApiException(404, '没有这个内容。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('社区')); await tester.pumpAndSettle();
    await tester.tap(find.text('几何')); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topology')), findsNothing);
    await tester.tap(find.byKey(const Key('community-number-theory'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(CommunityPage))).pop(); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topology')), findsNothing);
    expect(find.byKey(const Key('community-number-theory')), findsOneWidget);
  });

  testWidgets('late older response cannot overwrite a newer reload', (tester) async {
    var reads = 0;
    final old = Completer<Map<String, dynamic>>(), fresh = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') {
        reads++; if (reads == 1) return page([topic(102)]);
        if (reads == 2) return old.future;
        return fresh.future;
      }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('reload-community'))); await tester.pump();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed); await tester.pump();
    fresh.complete(page([topic(103)])); await tester.pumpAndSettle();
    old.complete(page([topic(102)])); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-102')), findsNothing);
  });

  testWidgets('fast sort changes ignore older responses', (tester) async {
    final newer = Completer<Map<String, dynamic>>(), activity = Completer<Map<String, dynamic>>();
    var activityReads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') {
        activityReads++; return activityReads == 1 ? page([topic(102)]) : activity.future;
      }
      if (path == '/api/v1/communities/number-theory?sort=new') return newer.future;
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pump();
    await tester.tap(find.byKey(const Key('community-sort-activity'))); await tester.pump();
    activity.complete(page([topic(104)])); await tester.pumpAndSettle();
    newer.complete(page([topic(103)], sort: 'new')); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-104')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-103')), findsNothing);
  });

  testWidgets('latest sort keeps its own cursor and remains selected when returning', (tester) async {
    final calls = <String>[];
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      calls.add(path);
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102)]);
      if (path == '/api/v1/communities/number-theory?sort=new') return page([topic(102)], sort: 'new', cursor: 'new-cursor');
      if (path == '/api/v1/communities/number-theory?sort=new&cursor=new-cursor') return page([topic(103)], sort: 'new');
      if (path == '/api/v1/discussions/102?postNumber=1') {
        final body = Map<String, dynamic>.from(bundle.discussion(102)!);
        body['targetPostNumber'] = 1; body['targetState'] = 'visible'; return body;
      }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-103')), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('community-topic-102')));
    await tester.tap(find.byKey(const Key('community-topic-102'))); await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop(); await tester.pumpAndSettle();
    expect(calls.where((path) => path == '/api/v1/communities/number-theory?sort=new').length, 2);
    expect(find.byKey(const Key('community-topic-102')), findsOneWidget);
  });

  testWidgets('scrolling to the bottom requests the next page only once', (tester) async {
    final pending = Completer<Map<String, dynamic>>(); var moreReads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([for (var id = 200; id < 220; id++) topic(id)], cursor: 'next-1');
      if (path.contains('cursor=')) { moreReads++; return pending.future; }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.drag(find.byKey(const Key('community-topic-list')), const Offset(0, -5000));
    await tester.pumpAndSettle();
    expect(moreReads, 1);
    await tester.drag(find.byKey(const Key('community-topic-list')), const Offset(0, -500));
    await tester.pumpAndSettle(); expect(moreReads, 1);
    pending.complete(page([topic(300)])); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-300')), findsOneWidget);
  });

  testWidgets('mouse wheel scrolling to the bottom also loads the next page', (tester) async {
    var moreReads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([for (var id = 200; id < 220; id++) topic(id)], cursor: 'next-1');
      if (path.contains('cursor=')) { moreReads++; return page([topic(300)]); }
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.sendEventToBinding(PointerScrollEvent(
      position: tester.getCenter(find.byKey(const Key('community-topic-list'))),
      scrollDelta: const Offset(0, 5000),
    ));
    await tester.pumpAndSettle();
    expect(moreReads, 1);
    expect(find.byKey(const Key('community-topic-300')), findsOneWidget);
  });

  testWidgets('changing sort while another page is loading drops that old page', (tester) async {
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102)], cursor: 'old-cursor');
      if (path == '/api/v1/communities/number-theory?cursor=old-cursor') return pending.future;
      if (path == '/api/v1/communities/number-theory?sort=new') return page([topic(104)], sort: 'new');
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.ensureVisible(find.byKey(const Key('community-load-more')));
    await tester.tap(find.byKey(const Key('community-load-more'))); await tester.pump();
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pumpAndSettle();
    pending.complete(page([topic(103)])); await tester.pumpAndSettle();
    expect(find.byKey(const Key('community-topic-104')), findsOneWidget);
    expect(find.byKey(const Key('community-topic-103')), findsNothing);
  });

  testWidgets('a response for the wrong sort is not shown', (tester) async {
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return bundle.raw['home'] as Map<String, dynamic>;
      if (path == '/api/v1/communities') return index();
      if (path == '/api/v1/communities/number-theory') return page([topic(102)]);
      if (path == '/api/v1/communities/number-theory?sort=new') return page([topic(103)]);
      throw ApiException(404, '没有这个内容。');
    });
    await openCommunity(tester, api);
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pumpAndSettle();
    expect(find.text('专题暂时不能读取，请重试。'), findsOneWidget);
    expect(find.byKey(const Key('community-topic-103')), findsNothing);
  });

  testWidgets('offline fixture uses publication or activity time with stable ties', (tester) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle)); await tester.pumpAndSettle();
    await tester.tap(find.text('社区')); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('community-number-theory'))); await tester.pumpAndSettle();
    expect(tester.getTopLeft(find.byKey(const Key('community-topic-101'))).dy,
      lessThan(tester.getTopLeft(find.byKey(const Key('community-topic-102'))).dy));
    await tester.tap(find.byKey(const Key('community-sort-new'))); await tester.pumpAndSettle();
    expect(tester.getTopLeft(find.byKey(const Key('community-topic-102'))).dy,
      lessThan(tester.getTopLeft(find.byKey(const Key('community-topic-103'))).dy));
  });
}
