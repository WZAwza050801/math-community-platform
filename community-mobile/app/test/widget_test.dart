import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/report_store.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_math_fork/flutter_math.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

class _MemoryReportStore extends ReportStore {
  final records = <String, Map<String, dynamic>>{};
  final unsent = <String, Map<String, dynamic>>{};
  final unsentRevisions = <String, String>{};
  int generation = 0;
  bool failSave = false;
  @override
  Future<ReportClearResult> clearAccount(String origin, String owner) async {
    final prefix = '$origin/$owner/';
    final keys = records.keys.where((item) => item.startsWith(prefix)).toList();
    for (final item in keys) { records.remove(item); }
    for (final item in unsent.keys.where((item) => item.startsWith(prefix)).toList()) {
      unsent.remove(item);
      unsentRevisions.remove(item);
    }
    return ReportClearResult(removed: keys.length, unidentifiable: 0);
  }
  String key(String origin, String owner, int topicId, int postNumber) => '$origin/$owner/$topicId/$postNumber';
  @override
  Future<ReplyDraftSnapshot> loadUnsent(String origin, String owner, int topicId, int postNumber) async {
    final k = key(origin, owner, topicId, postNumber);
    return ReplyDraftSnapshot(unsent[k], unsentRevisions[k]);
  }
  @override
  Future<String> saveUnsent(String origin, String owner, int topicId, int postNumber,
      {required String? rule, required String note, required String intentId, required Future<String?> expected}) async {
    final k = key(origin, owner, topicId, postNumber);
    final previous = await expected;
    if (unsentRevisions[k] != previous) throw const ReplyDraftConflict();
    unsent[k] = {'note': note, 'ruleCode': rule, 'intentId': intentId};
    return unsentRevisions[k] = '${++generation}';
  }
  @override
  Future<bool> discardUnsent(String origin, String owner, int topicId, int postNumber,
      {required Future<String?> expected}) async {
    final k = key(origin, owner, topicId, postNumber);
    if (unsentRevisions[k] != await expected) return false;
    unsent.remove(k);
    unsentRevisions[k] = '${++generation}';
    return true;
  }
  @override
  Future<Map<String, dynamic>?> load(String origin, String owner, int topicId, int postNumber) async {
    final record = records[key(origin, owner, topicId, postNumber)];
    if (record?['corrupt'] == true) throw const FormatException('damaged');
    return record;
  }
  @override
  Future<void> save(String origin, String owner, int topicId, int postNumber, Map<String, dynamic> body) async {
    if (failSave) throw StateError('storage unavailable');
    records[key(origin, owner, topicId, postNumber)] = Map.of(body);
  }
  @override
  Future<void> clearIfMatches(String origin, String owner, int topicId, int postNumber, String intentId) async {
    final k = key(origin, owner, topicId, postNumber);
    if (records[k]?['intentId'] == intentId) records.remove(k);
  }
  @override
  Future<String?> fingerprint(String origin, String owner, int topicId, int postNumber) async =>
      records[key(origin, owner, topicId, postNumber)]?.toString();
  @override
  Future<bool> discardIfFingerprint(String origin, String owner, int topicId, int postNumber, String expected) async {
    final k = key(origin, owner, topicId, postNumber);
    if (records[k]?.toString() != expected) return false;
    records.remove(k);
    return true;
  }
}

void main() {
  late DemoBundle bundle;

  setUp(() {
    bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
  });

  testWidgets('proof preview uses server blocks and discards stale responses', (tester) async {
    final pending = <Completer<Map<String, dynamic>>>[];
    final requests = <Map<String, dynamic>>[];
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) {
      if (path == '/api/v1/content/preview') {
        expect(method, 'POST');
        expect(token, isNull);
        requests.add(Map.of(json!));
        final result = Completer<Map<String, dynamic>>();
        pending.add(result);
        return result.future;
      }
      if (path == '/api/v1/home') return Future.value({'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'});
      return Future.value({'items': <Object>[]});
    })..token = 'session-a'..user = {'forumUserId': 17, 'handle': 'lin-an'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('proof-body')));
    await tester.enterText(find.byKey(const Key('proof-body')), r'草稿 $$x^2$$');
    final controller = tester.widget<TextField>(find.byKey(const Key('proof-body'))).controller!;
    await tester.ensureVisible(find.byKey(const Key('preview-proof')));
    await tester.tap(find.byKey(const Key('preview-proof')));
    await tester.pump();
    expect(requests.single['sourceMarkdown'], r'草稿 $$x^2$$');
    controller.text = '修改后的草稿';
    pending.first.complete({'blocks': [{'type': 'paragraph', 'inlines': [{'type': 'text', 'text': '过期预览'}]}]});
    await tester.pumpAndSettle();
    expect(find.text('过期预览'), findsNothing);
    await tester.ensureVisible(find.byKey(const Key('preview-proof')));
    await tester.tap(find.byKey(const Key('preview-proof')));
    await tester.pump();
    pending.last.complete({'blocks': [{'type': 'formula', 'text': 'x^2'}]});
    await tester.pumpAndSettle();
    expect(find.text('仅供核对，尚未发表。'), findsOneWidget);
    expect(find.byKey(const Key('formula-block-0')), findsOneWidget);
    expect(controller.text, '修改后的草稿');
    expect(requests, hasLength(2));
  });

  test('shared fixture keeps the website ids', () {
    expect(bundle.topTopicIds, [
      102,
      101,
      103,
      104,
      105,
      106,
      107,
      108,
      109,
      110,
    ]);
    expect(bundle.floorLink['topicId'], 102);
    expect(bundle.floorLink['postNumber'], 3);
    expect(bundle.problem['problemUid'], 'Q-A');
    expect(bundle.problem['overallStatus'], 'pending_verification');
  });

  testWidgets('a failed live home never displays the offline fixture', (tester) async {
    final pendingHome = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) => pendingHome.future);
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pump();
    expect(find.byKey(const Key('news-news-demo-01')), findsNothing);
    pendingHome.completeError(ApiException(0, '无法连接网站，请检查网络后重试。'));
    await tester.pumpAndSettle();
    expect(find.text('无法连接网站，请检查网络后重试。'), findsOneWidget);
    expect(find.byKey(const Key('news-news-demo-01')), findsNothing);
    expect(find.text('暂时没有公开新闻。'), findsNothing);
  });

  testWidgets('an older home response cannot restore data after a newer error', (tester) async {
    final old = Completer<Map<String, dynamic>>();
    var requests = 0;
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) {
        requests++;
        if (requests == 1) return old.future;
        return Future.error(ApiException(0, '新请求失败。'));
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pump();
    await tester.tap(find.byKey(const Key('reload-home')));
    await tester.pumpAndSettle();
    old.complete({'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'});
    await tester.pumpAndSettle();
    expect(find.text('新请求失败。'), findsOneWidget);
    expect(find.byKey(const Key('news-news-demo-01')), findsNothing);
  });

  testWidgets('problem list reads the live API and loads its next page', (tester) async {
    final calls = <String>[];
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        calls.add(path);
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/problems') {
          return {'items': [
            {'problemUid': 'Q-Z', 'title': '真实问题 Z', 'overallStatus': 'pending_verification'}
          ], 'nextCursor': 'next-1'};
        }
        if (path == '/api/v1/problems?cursor=next-1') {
          return {'items': [
            {'problemUid': 'Q-Y', 'title': '真实问题 Y', 'overallStatus': 'open'}
          ], 'nextCursor': null};
        }
        if (path == '/api/v1/problems/Q-Y') {
          return {
            'problemUid': 'Q-Y', 'title': '真实问题 Y', 'statement': '测试陈述',
            'assumptions': '', 'overallStatusLabel': '待核验', 'events': [], 'sources': [], 'discussions': []
          };
        }
        throw ApiException(404, '没有该问题。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('开放问题'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('problem-Q-A')), findsNothing);
    expect(find.byKey(const Key('problem-Q-Z')), findsOneWidget);
    await tester.tap(find.byKey(const Key('load-more-problems')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('problem-Q-Y')), findsOneWidget);
    await tester.tap(find.byKey(const Key('problem-Q-Y')));
    await tester.pumpAndSettle();
    expect(calls, contains('/api/v1/problems/Q-Y'));
    expect(find.text('待核验'), findsOneWidget);
  });

  testWidgets('problem list shows an API error instead of a fixture', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        throw ApiException(0, '问题列表网络不可用。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('开放问题'));
    await tester.pumpAndSettle();
    expect(find.text('问题列表网络不可用。'), findsOneWidget);
    expect(find.byKey(const Key('problem-Q-A')), findsNothing);
  });

  testWidgets('problem evidence distinguishes special case and retraction and opens its own source', (tester) async {
    final semantics = tester.ensureSemantics();
    try {
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/problems/Q-A') return bundle.problem;
        if (path == '/api/v1/sources/source-02') {
          return {'id': 'source-02', 'title': '服务端特例来源', 'locator': '第 1 节', 'note': '合成来源'};
        }
        throw ApiException(404, '来源不可读取。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openProblem(tester.element(find.text('数学社区')), bundle, api: api);
    await tester.pumpAndSettle();
    expect(find.text('当前状态待核验'), findsOneWidget);
    final problemScroll = find.descendant(of: find.byType(ProblemPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('event-E2')), 300, scrollable: problemScroll);
    await tester.pumpAndSettle();
    expect(find.textContaining('范围：特例'), findsWidgets);
    expect(find.bySemanticsLabel(RegExp('范围：特例')), findsWidgets);
    expect(find.bySemanticsLabel(RegExp('核验状态：已接纳')), findsWidgets);
    expect(find.textContaining('核验状态：已接纳'), findsWidgets);
    expect(find.textContaining('后续更正或撤回：E3'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('event-source-E2')));
    await tester.tap(find.byKey(const Key('event-source-E2')));
    await tester.pumpAndSettle();
    expect(find.text('服务端特例来源'), findsOneWidget);
    Navigator.of(tester.element(find.byType(SourcePage))).pop();
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('event-E3')), 300, scrollable: problemScroll);
    await tester.pumpAndSettle();
    expect(find.textContaining('撤回'), findsWidgets);
    expect(find.textContaining('更正或撤回事件：E2'), findsOneWidget);
    } finally {
      semantics.dispose();
    }
  });

  testWidgets('overall verification shows basis status from the server', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/problems/Q-A') {
        return {...bundle.problem, 'events': [
          {'id': 'D1', 'type': 'overall_verification', 'scope': 'overall', 'verificationStatus': 'accepted',
           'basisState': 'valid', 'basisEventIds': ['E5', 'E6'], 'sourceVersionState': 'changed'},
          {'id': 'D2', 'type': 'overall_verification', 'scope': 'overall', 'verificationStatus': 'accepted',
           'basisState': 'unavailable', 'basisEventIds': <String>[], 'sourceVersionState': 'unverified'},
        ]};
      }
      return {};
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openProblem(tester.element(find.text('数学社区')), bundle, api: api);
    await tester.pumpAndSettle();
    final scroll = find.descendant(of: find.byType(ProblemPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('event-D1')), 200, scrollable: scroll);
    expect(find.text('总体核验依据：E5、E6'), findsOneWidget);
    expect(find.text('来源楼层版本已变化，原核验需要重新确认。'), findsOneWidget);
    await tester.scrollUntilVisible(find.byKey(const Key('event-D2')), 200, scrollable: scroll);
    expect(find.text('总体核验依据目前不可用或已失效。'), findsOneWidget);
    expect(find.text('来源楼层版本未记录，原核验需要重新确认。'), findsOneWidget);
  });

  testWidgets('offline evidence opens the special-case fixture source', (tester) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.pumpAndSettle();
    openProblem(tester.element(find.text('数学社区')), bundle);
    await tester.pumpAndSettle();
    final scroll = find.descendant(of: find.byType(ProblemPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('event-source-E2')), 300, scrollable: scroll);
    await tester.tap(find.byKey(const Key('event-source-E2')));
    await tester.pumpAndSettle();
    expect(find.text('特例说明'), findsOneWidget);
    expect(find.text('第 1 节'), findsOneWidget);
  });

  testWidgets('source detail shows the original address and associated problem', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async => {
        'id': 'source-02', 'title': '授权测试来源', 'locator': '第 1 节',
        'problemUid': 'Q-B', 'href': 'https://example.test/paper#section-1',
        'note': '来源说明未提供。',
      });
    await tester.pumpWidget(MaterialApp(home: SourcePage(bundle: bundle, sourceId: 'source-02', api: api)));
    await tester.pumpAndSettle();
    expect(find.text('关联问题：Q-B'), findsOneWidget);
    expect(find.text('https://example.test/paper#section-1'), findsOneWidget);
    expect(find.text('复制来源地址'), findsOneWidget);
    expect(find.textContaining('合成'), findsNothing);
  });

  testWidgets('return from evidence rechecks the actual visited floor', (tester) async {
    var withdrawn = false;
    var discussionReads = 0;
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/discussions/102?postNumber=4') {
          discussionReads++;
          final data = bundle.discussion(102)!;
          return {...data, 'targetPostNumber': 4, 'targetState': withdrawn ? 'withdrawn' : 'visible',
            'posts': (data['posts'] as List).where((post) => !withdrawn || post['postNumber'] != 4).toList()};
        }
        if (path == '/api/v1/problems/Q-A') return bundle.problem;
        if (path == '/api/v1/sources/source-02') {
          return {'id': 'source-02', 'title': '特例来源', 'locator': '第 1 节', 'problemUid': 'Q-B'};
        }
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 4, api: api);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-problem')));
    await tester.pumpAndSettle();
    expect(find.text('返回讨论 102 第 4 楼'), findsOneWidget);
    final scroll = find.descendant(of: find.byType(ProblemPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('event-source-E2')), 300, scrollable: scroll);
    await tester.tap(find.byKey(const Key('event-source-E2')));
    await tester.pumpAndSettle();
    expect(find.text('关联问题：Q-B'), findsOneWidget);
    Navigator.of(tester.element(find.byType(SourcePage))).pop();
    await tester.pumpAndSettle();
    withdrawn = true;
    await tester.scrollUntilVisible(find.byKey(const Key('back-floor')), -300, scrollable: scroll);
    await tester.drag(scroll, const Offset(0, 160));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('back-floor')));
    await tester.pumpAndSettle();
    expect(discussionReads, 2);
    expect(find.text('这一楼已经撤下。'), findsOneWidget);
    expect(find.byKey(const Key('quote-floor')), findsNothing);
    expect(find.byKey(const Key('open-problem')), findsNothing);
  });

  testWidgets('a late discussion response cannot revive a withdrawn floor', (tester) async {
    final old = Completer<Map<String, dynamic>>();
    var reads = 0;
    final data = bundle.discussion(102)!;
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) {
        if (path == '/api/v1/home') return Future.value({'news': [], 'topTopics': []});
        if (path == '/api/v1/discussions/102?postNumber=4') {
          reads++;
          if (reads == 2) return old.future;
          return Future.value(reads == 1 ? {...data, 'targetPostNumber': 4, 'targetState': 'visible'} : {
            ...data, 'targetPostNumber': 4, 'targetState': 'withdrawn',
            'posts': (data['posts'] as List).where((post) => post['postNumber'] != 4).toList()
          });
        }
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 4, api: api);
    await tester.pumpAndSettle();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    expect(reads, 2);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(reads, 3);
    expect(find.text('这一楼已经撤下。'), findsOneWidget);
    old.complete({...data, 'targetPostNumber': 4, 'targetState': 'visible'});
    await tester.pumpAndSettle();
    expect(find.text('这一楼已经撤下。'), findsOneWidget);
    expect(find.byKey(const Key('quote-floor')), findsNothing);
  });

  testWidgets('an unrelated problem association cannot claim a return floor', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/problems/Q-A') {
          return {...bundle.problem, 'discussions': [{'topicId': 103, 'postNumber': 2}]};
        }
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openProblem(tester.element(find.text('数学社区')), bundle, uid: 'Q-A',
        returnTopicId: 102, returnPostNumber: 4, api: api);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('back-floor')), findsNothing);
    expect(find.text('查看相关讨论 103 第 2 楼'), findsOneWidget);
  });

  testWidgets('returning from a source rechecks whether the problem is still public', (tester) async {
    var removed = false;
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/problems/Q-A') {
          if (removed) throw ApiException(404, '问题已撤下。');
          return bundle.problem;
        }
        if (path == '/api/v1/sources/source-01') {
          return {'id': 'source-01', 'title': '来源标题', 'locator': '第 2 节'};
        }
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openProblem(tester.element(find.text('数学社区')), bundle, api: api);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('source-source-01')));
    await tester.pumpAndSettle();
    removed = true;
    Navigator.of(tester.element(find.byType(SourcePage))).pop();
    await tester.pumpAndSettle();
    expect(find.text('问题已撤下。'), findsOneWidget);
    expect(find.text('当前状态待核验'), findsNothing);
  });

  testWidgets('returning from a problem rechecks whether the news is still public', (tester) async {
    var removed = false;
    final news = {...bundle.news.first, 'body': '旧新闻正文', 'problemUids': ['Q-A']};
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': []};
        if (path == '/api/v1/news/news-demo-01') {
          if (removed) throw ApiException(404, '新闻已撤下。');
          return news;
        }
        if (path == '/api/v1/problems/Q-A') return bundle.problem;
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-problem')));
    await tester.pumpAndSettle();
    removed = true;
    Navigator.of(tester.element(find.byType(ProblemPage))).pop();
    await tester.pumpAndSettle();
    expect(find.text('新闻已撤下。'), findsOneWidget);
    expect(find.text('旧新闻正文'), findsNothing);
  });

  for (final kind in ['news', 'problem', 'source']) {
    testWidgets('$kind drops late public content after foreground revalidation', (tester) async {
      final pending = Completer<Map<String, dynamic>>();
      var reads = 0;
      final testedPath = switch (kind) {
        'news' => '/api/v1/news/news-demo-01',
        'problem' => '/api/v1/problems/Q-A',
        _ => '/api/v1/sources/source-01',
      };
      final news = {...bundle.news.first, 'body': '旧新闻正文', 'problemUids': ['Q-A']};
      final source = {'id': 'source-01', 'title': '旧来源标题', 'locator': '第 2 节'};
      final original = switch (kind) { 'news' => news, 'problem' => bundle.problem, _ => source };
      final api = CommunityApi(origin: 'http://127.0.0.1',
        send: (method, path, json, token) {
          if (path == '/api/v1/home') return Future.value({'news': bundle.news, 'topTopics': []});
          if (path == testedPath) {
            reads++;
            if (reads == 1) return Future.value(original);
            if (reads == 2) return pending.future;
            return Future.error(ApiException(404, '$kind 已撤下。'));
          }
          if (path == '/api/v1/problems/Q-A') return Future.value(bundle.problem);
          throw ApiException(404, '没有这个公开内容。');
        });
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      if (kind == 'news') {
        await tester.tap(find.byKey(const Key('news-news-demo-01')));
      } else {
        openProblem(tester.element(find.text('数学社区')), bundle, api: api);
        await tester.pumpAndSettle();
        if (kind == 'source') await tester.tap(find.byKey(const Key('source-source-01')));
      }
      await tester.pumpAndSettle();
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pump();
      expect(reads, 2);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(reads, 3);
      expect(find.text('$kind 已撤下。'), findsOneWidget);
      pending.complete(original);
      await tester.pumpAndSettle();
      expect(find.text('$kind 已撤下。'), findsOneWidget);
    });
  }

  testWidgets('refreshing the problem list ignores an older response', (tester) async {
    final old = Completer<Map<String, dynamic>>();
    var requests = 0;
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) {
        if (path == '/api/v1/home') return Future.value({'news': [], 'topTopics': []});
        requests++;
        if (requests == 1) return old.future;
        return Future.value({'items': [{'problemUid': 'Q-NEW', 'title': '新问题'}], 'nextCursor': null});
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('开放问题'));
    await tester.pump();
    await tester.tap(find.byKey(const Key('reload-problems')));
    await tester.pumpAndSettle();
    old.complete({'items': [{'problemUid': 'Q-OLD', 'title': '旧问题'}], 'nextCursor': null});
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('problem-Q-NEW')), findsOneWidget);
    expect(find.byKey(const Key('problem-Q-OLD')), findsNothing);
  });

  testWidgets('restores the discussion target after process restoration', (
    tester,
  ) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-problem')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('source-source-01')));
    await tester.pumpAndSettle();

    expect(find.text('合成讲义：紧性假设笔记'), findsOneWidget);
    await tester.restartAndRestore();
    await tester.pumpAndSettle();
    expect(find.text('合成讲义：紧性假设笔记'), findsOneWidget);

    Navigator.of(tester.element(find.byType(SourcePage))).pop();
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('back-floor')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('post-3')), findsOneWidget);
  });

  testWidgets('restores the search query and refreshes its result list', (
    tester,
  ) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), '数论');
    await tester.tap(find.byKey(const Key('run-search')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-Q-A')), findsOneWidget);

    await tester.restartAndRestore();
    await tester.pumpAndSettle();

    expect(
      tester
          .widget<TextField>(find.byKey(const Key('search-box')))
          .controller!
          .text,
      '数论',
    );
    expect(find.byKey(const Key('hit-Q-A')), findsOneWidget);
  });

  testWidgets('search handles new queries, pagination and server news and discussion ids', (tester) async {
    final old = Completer<Map<String, dynamic>>();
    final paths = <String>[];
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) {
        paths.add(path);
        if (path == '/api/v1/home') return Future.value({'news': [], 'topTopics': []});
        if (path == '/api/v1/search?q=old') return old.future;
        if (path == '/api/v1/search?q=new') {
          return Future.value({'items': [
            {'kind': 'news', 'id': 'news-database-id', 'slug': 'independent-slug', 'title': '新新闻'},
            {'kind': 'discussion', 'id': '101', 'title': '新讨论'}
          ], 'nextCursor': 'cursor-1'});
        }
        if (path == '/api/v1/search?q=new&cursor=cursor-1') {
          return Future.value({'items': [
            {'kind': 'problem', 'id': 'Q-B', 'title': '下一页问题'}
          ], 'nextCursor': null});
        }
        if (path == '/api/v1/news/independent-slug') {
          return Future.value({'slug': 'independent-slug', 'title': '新新闻详情', 'summary': '', 'problemUids': []});
        }
        if (path == '/api/v1/discussions/101?postNumber=1') {
          return Future.value({...bundle.discussion(102)!, 'targetPostNumber': 1, 'targetState': 'visible'});
        }
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'old');
    await tester.tap(find.byKey(const Key('run-search')));
    await tester.pump();
    await tester.enterText(find.byKey(const Key('search-box')), 'new');
    await tester.pump();
    await tester.tap(find.byKey(const Key('run-search')));
    await tester.pumpAndSettle();
    old.complete({'items': [{'kind': 'problem', 'id': 'OLD', 'title': '旧结果'}]});
    await tester.pumpAndSettle();
    expect(find.text('旧结果'), findsNothing);
    expect(find.text('新新闻'), findsOneWidget);
    tester.testTextInput.hide();
    await tester.pumpAndSettle();
    final searchScroll = find.descendant(of: find.byType(SearchPage), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-more-search')), 200, scrollable: searchScroll);
    await tester.tap(find.byKey(const Key('load-more-search')));
    await tester.pumpAndSettle();
    expect(find.text('下一页问题'), findsOneWidget);
    await tester.tap(find.byKey(const Key('hit-news-database-id')));
    await tester.pumpAndSettle();
    expect(find.text('新新闻详情'), findsOneWidget);
    Navigator.of(tester.element(find.byType(NewsPage))).pop();
    await tester.pumpAndSettle();
    expect(paths.where((path) => path == '/api/v1/search?q=new').length, 2);
    await tester.tap(find.byKey(const Key('hit-101')));
    await tester.pumpAndSettle();
    expect(paths, contains('/api/v1/news/independent-slug'));
    expect(paths, contains('/api/v1/discussions/101?postNumber=1'));
  });

  testWidgets('older search results open the news URL slug instead of its id', (tester) async {
    final paths = <String>[];
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        paths.add(path);
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/search?q=news') {
          return {'items': [
            {'kind': 'news', 'id': 'database-id', 'publicUrl': 'http://127.0.0.1/news/real-slug', 'title': '旧接口新闻'}
          ]};
        }
        if (path == '/api/v1/news/real-slug') return {'title': '新闻正文', 'summary': '', 'problemUids': []};
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'news');
    await tester.tap(find.byKey(const Key('run-search')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('hit-database-id')));
    await tester.pumpAndSettle();
    expect(find.text('新闻正文'), findsOneWidget);
    expect(paths, contains('/api/v1/news/real-slug'));
  });

  testWidgets('search can continue after an empty filtered page', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/search?q=test') return {'items': [], 'nextCursor': 'next-1'};
        if (path == '/api/v1/search?q=test&cursor=next-1') {
          return {'items': [{'kind': 'problem', 'id': 'Q-A', 'title': '下一页结果'}], 'nextCursor': null};
        }
        throw ApiException(404, '没有这个公开内容。');
      });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-search')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), 'test');
    await tester.tap(find.byKey(const Key('run-search')));
    await tester.pumpAndSettle();
    expect(find.text('本页没有公开结果，可继续加载。'), findsOneWidget);
    await tester.tap(find.byKey(const Key('load-more-search')));
    await tester.pumpAndSettle();
    expect(find.text('下一页结果'), findsOneWidget);
  });

  testWidgets('pending proof and revision survive logout and account switching', (tester) async {
    final statusRequests = <String>[];
    final api = CommunityApi(origin: 'http://127.0.0.1:8000', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login') {
        final isB = json!['email'] == 'b@example.test';
        return {'token': isB ? 'session-b' : 'session-a', 'user': {
          'forumUserId': isB ? 'b' : 'a', 'handle': isB ? 'bob' : 'alice',
          'nickname': isB ? 'Bob' : 'Alice', 'researchAreas': <String>[],
        }};
      }
      if (path == '/api/v1/auth/logout') return {'ok': true, 'accountClosed': false};
      if (path == '/api/v1/me/notifications') return {'items': <Object>[]};
      if (path == '/api/v1/me/posts') return {'topics': <Object>[], 'replies': <Object>[]};
      if (path.startsWith('/api/v1/me/submissions/topic/')) {
        statusRequests.add(path);
        return {'found': true, 'kind': 'topic', 'topicId': 117, 'state': 'pending'};
      }
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    dynamic state = tester.state(find.byType(AccountTab));
    state.title.value.text = 'A 的证明';
    state.body.value.text = 'A 的私人正文';
    state.proofResultPending.value = true;
    state.revisionBody.value.text = 'A 的退回稿';
    state.revisionTopicId.value = 221;
    state.revisionExpectedVersion.value = 2;
    state.revisionResultPending.value = true;
    final intent = state.proofIntent.value as String;
    await state.logout();
    await tester.pumpAndSettle();
    expect(api.token, isNull);
    await tester.restartAndRestore();
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    state = tester.state(find.byType(AccountTab));
    state.email.text = 'b@example.test';
    await state.login();
    await tester.pumpAndSettle();
    expect(state.body.value.text, isEmpty);
    expect(state.revisionBody.value.text, isEmpty);
    state.body.value.text = 'B 的私人正文';
    state.email.text = 'a@example.test';
    await state.login();
    await tester.pumpAndSettle();
    expect(state.title.value.text, 'A 的证明');
    expect(state.body.value.text, 'A 的私人正文');
    expect(state.revisionBody.value.text, 'A 的退回稿');
    expect(state.revisionResultPending.value, isTrue);
    expect(state.proofIntent.value, intent);
    expect(state.proofResultPending.value, isTrue);
    await state.publish();
    await tester.pumpAndSettle();
    expect(statusRequests, ['/api/v1/me/submissions/topic/$intent']);
  });

  testWidgets('unattributed legacy drafts need confirmation and never overwrite current content', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1:8000', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login') {
        return {'token': 'session-a', 'user': {
          'forumUserId': 'a', 'handle': 'alice', 'researchAreas': <String>[],
        }};
      }
      if (path == '/api/v1/me/notifications') return {'items': <Object>[]};
      if (path == '/api/v1/me/posts') return {'topics': <Object>[], 'replies': <Object>[]};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.title.value.text = '旧版证明';
    state.body.value.text = '来源待确认的正文';
    state.proofOrigin.value = null;
    state.proofResultPending.value = true;
    await state.login();
    await tester.pumpAndSettle();
    expect(state.body.value.text, isEmpty);
    expect(state.savedDrafts.value, contains('来源待确认的正文'));
    state.body.value.text = '当前服务的新草稿';
    final blocked = state.restoreLegacyDrafts() as Future<void>;
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认恢复'));
    await tester.pumpAndSettle();
    await blocked;
    expect(state.body.value.text, '当前服务的新草稿');
    expect(state.savedDrafts.value, contains('来源待确认的正文'));
    state.body.value.clear();
    final restore = state.restoreLegacyDrafts() as Future<void>;
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认恢复'));
    await tester.pumpAndSettle();
    await restore;
    expect(state.body.value.text, '来源待确认的正文');
    expect(state.proofResultPending.value, isTrue);
    expect(state.proofOrigin.value, api.origin);
  });

  testWidgets('corrupt saved draft data is not overwritten on logout', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1:8000', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/logout') return {'ok': true, 'accountClosed': false};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.body.value.text = '未提交的草稿';
    state.savedDrafts.value = '[{"owner":"a","origin":"http://127.0.0.1:8000","proof":"damaged"}]';
    final corrupt = state.savedDrafts.value as String;
    await state.logout();
    await tester.pumpAndSettle();
    expect(state.savedDrafts.value, corrupt);
    expect(state.body.value.text, '未提交的草稿');
    expect(state.message, contains('原草稿仍保留'));
  });

  testWidgets('old account submission cannot unlock a newer account submission', (tester) async {
    final first = Completer<Map<String, dynamic>>();
    final second = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1:8000', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login') {
        return {'token': 'session-b', 'user': {
          'forumUserId': 'b', 'handle': 'bob', 'researchAreas': <String>[],
        }};
      }
      if (path == '/api/v1/me/notifications') return {'items': <Object>[]};
      if (path == '/api/v1/me/posts') return {'topics': <Object>[], 'replies': <Object>[]};
      if (path == '/api/v1/discussions' && method == 'POST') return token == 'session-a' ? first.future : second.future;
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.title.value.text = 'A 证明';
    state.body.value.text = 'A 正文';
    final old = state.publish() as Future<void>;
    await tester.pump();
    await state.login();
    await tester.pump();
    state.title.value.text = 'B 证明';
    state.body.value.text = 'B 正文';
    final current = state.publish() as Future<void>;
    await tester.pump();
    expect(state.publishingProof, isTrue);
    first.complete({'topicId': 117, 'state': 'pending'});
    await old;
    await tester.pump();
    expect(state.publishingProof, isTrue);
    expect(state.proofResultPending.value, isTrue);
    second.complete({'topicId': 118, 'state': 'pending'});
    await current;
    await tester.pumpAndSettle();
    expect(state.publishingProof, isFalse);
    expect(state.proofWasSubmitted.value, isTrue);
  });

  testWidgets('draft deletion confirmation cannot erase a newer session', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1:8000', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/logout') return {'ok': true, 'accountClosed': false};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.body.value.text = 'A 私人草稿';
    await state.logout();
    await tester.pumpAndSettle();
    final saved = state.savedDrafts.value as String;
    final pending = state.discardSavedDrafts() as Future<void>;
    await tester.pumpAndSettle();
    api.token = 'session-b';
    api.user = {'forumUserId': 'b'};
    await tester.tap(find.text('确认清除'));
    await tester.pumpAndSettle();
    await pending;
    expect(state.savedDrafts.value, saved);
  });

  testWidgets('the same account id on another server cannot access the first server draft', (tester) async {
    CommunityApi makeApi(String server, String token) => CommunityApi(
      origin: server,
      send: (method, path, json, sentToken) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/auth/login') {
          return {'token': token, 'user': {
            'forumUserId': 'same-id', 'handle': 'alice', 'researchAreas': <String>[],
          }};
        }
        if (path == '/api/v1/me/notifications') return {'items': <Object>[]};
        if (path == '/api/v1/me/posts') return {'topics': <Object>[], 'replies': <Object>[]};
        return {};
      },
    )..token = token..user = {'forumUserId': 'same-id', 'handle': 'alice'};
    final first = makeApi('http://127.0.0.1:8000', 'token-a');
    final second = makeApi('http://127.0.0.1:8001', 'token-b');
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: first));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    dynamic state = tester.state(find.byType(AccountTab));
    state.title.value.text = '第一站证明';
    state.body.value.text = '第一站私人正文';
    state.myTopics = [{'topicId': 117, 'title': '第一站私人主题'}];
    state.bio.text = '第一站私人资料';
    state.password.text = '旧服务凭据';
    state.message = '第一站私人状态';
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: second));
    await tester.pumpAndSettle();
    state = tester.state(find.byType(AccountTab));
    expect(state.canUseProofDraft, isFalse);
    expect(state.myTopics, isEmpty);
    expect(state.bio.text, isEmpty);
    expect(state.password.text, isEmpty);
    expect(state.message, isNot('第一站私人状态'));
    await state.login();
    await tester.pumpAndSettle();
    expect(state.body.value.text, isEmpty);
    state.body.value.text = '第二站正文';
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: first));
    await tester.pumpAndSettle();
    state = tester.state(find.byType(AccountTab));
    expect(state.canUseProofDraft, isFalse);
    await state.login();
    await tester.pumpAndSettle();
    expect(state.body.value.text, '第一站私人正文');
  });

  testWidgets('late logout from another service cannot clear the current account page', (tester) async {
    final pendingLogout = Completer<Map<String, dynamic>>();
    CommunityApi makeApi(String server, String token, String owner) => CommunityApi(
      origin: server,
      send: (method, path, json, sentToken) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/auth/logout') return pendingLogout.future;
        return {};
      },
    )..token = token..user = {'forumUserId': owner};
    final first = makeApi('http://127.0.0.1:8000', 'token-a', 'a');
    final second = makeApi('http://127.0.0.1:8001', 'token-b', 'b');
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: first));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    dynamic state = tester.state(find.byType(AccountTab));
    final oldLogout = state.logout() as Future<void>;
    await tester.pump();
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: second));
    await tester.pumpAndSettle();
    state = tester.state(find.byType(AccountTab));
    state.myTopics = [{'topicId': 222, 'title': '第二站私人主题'}];
    pendingLogout.complete({'ok': true, 'accountClosed': false});
    await oldLogout;
    await tester.pump();
    expect(state.myTopics.single['title'], '第二站私人主题');
    expect(second.token, 'token-b');
  });

  testWidgets('restores a pending proof intent only for its account', (
    tester,
  ) async {
    final requests = <Map<String, dynamic>>[];
    final statusQueries = <String>[];
    var serverCreatedTopics = 0;
    final api =
        CommunityApi(
            origin: 'http://127.0.0.1',
            send: (method, path, json, token) async {
              if (path == '/api/v1/home') {
                return {
                  'news': bundle.news,
                  'topTopics': bundle.topTopics,
                  'topicsState': 'ok',
                };
              }
              if (path == '/api/v1/auth/login') {
                final accountB = json!['email'] == 'other@outside.example';
                return {
                  'token': accountB ? 'session-b' : 'session-a',
                  'user': {
                    'forumUserId': accountB ? 18 : 17,
                    'handle': accountB ? 'lin-yi' : 'lin-an',
                    'nickname': accountB ? '林一' : '林安',
                    'bio': '',
                    'researchAreas': <String>[],
                    'campusBadgeVisible': false,
                  },
                };
              }
              if (path == '/api/v1/me/notifications') {
                return {'items': <Object>[]};
              }
              if (path.startsWith('/api/v1/me/submissions/topic/')) {
                statusQueries.add('$path $token');
                return {
                  'found': true,
                  'kind': 'topic',
                  'topicId': 117,
                  'postNumber': 1,
                  'state': 'pending',
                  'version': 1,
                  'submissionId': 'topic-117',
                };
              }
              if (path == '/api/v1/discussions' && method == 'POST') {
                requests.add(Map<String, dynamic>.from(json!));
                if (requests.length == 1) {
                  serverCreatedTopics++;
                  throw ApiException(503, '服务器已写入，但响应在网络中丢失。');
                }
                return {'topicId': 117, 'state': 'pending'};
              }
              return {};
            },
          )
          ..token = 'session-a'
          ..user = {'forumUserId': 17, 'handle': 'lin-an'};

    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('proof-title')));
    await tester.enterText(find.byKey(const Key('proof-title')), '可恢复证明');
    await tester.ensureVisible(find.byKey(const Key('proof-body')));
    await tester.enterText(find.byKey(const Key('proof-body')), '共享唯一意图键');
    await tester.ensureVisible(find.byKey(const Key('publish-proof')));
    await tester.tap(find.byKey(const Key('publish-proof')));
    await tester.pumpAndSettle();
    expect(requests, hasLength(1));
    final intentId = requests.single['intentId'];

    api.token = null;
    api.user = null;
    await tester.restartAndRestore();
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final restoredAccountScroll = find.descendant(
      of: find.byType(AccountTab),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    await tester.drag(restoredAccountScroll, const Offset(0, 1200));
    await tester.pumpAndSettle();
    expect(find.text('重新登录后恢复该账号的主题草稿。'), findsOneWidget);

    await tester.tap(find.byKey(const Key('login-button')));
    await tester.pumpAndSettle();
    expect(
      tester
          .widget<TextField>(find.byKey(const Key('proof-title')))
          .controller!
          .text,
      '可恢复证明',
    );
    await tester.scrollUntilVisible(find.byKey(const Key('publish-proof')), 200, scrollable: restoredAccountScroll);
    await Scrollable.ensureVisible(tester.element(find.byKey(const Key('publish-proof'))), alignment: 0.3);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('publish-proof')));
    await tester.pumpAndSettle();
    expect(requests, hasLength(1));
    expect(statusQueries, hasLength(1));
    expect(
      statusQueries.single,
      contains('/api/v1/me/submissions/topic/$intentId'),
    );
    expect(statusQueries.single, endsWith('session-a'));
    expect(serverCreatedTopics, 1);

    final accountScroll = find.descendant(
      of: find.byType(AccountTab),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    await tester.drag(accountScroll, const Offset(0, 900));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('login-email')));
    await tester.enterText(
      find.byKey(const Key('login-email')),
      'other@outside.example',
    );
    await tester.tap(find.byKey(const Key('login-button')));
    await tester.pumpAndSettle();
    expect(
      tester
          .widget<TextField>(find.byKey(const Key('proof-title')))
          .controller!
          .text,
      isEmpty,
    );
  });

  testWidgets('loads a returned draft and recovers an uncertain revision', (
    tester,
  ) async {
    final revisionRequests = <Map<String, dynamic>>[];
    final statusQueries = <String>[];
    final paths = <String>[];
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        paths.add(path);
        if (path == '/api/v1/home') {
          return {
            'news': bundle.news,
            'topTopics': bundle.topTopics,
            'topicsState': 'ok',
          };
        }
        if (path == '/api/v1/auth/login') {
          return {
            'token': 'session-a',
            'user': {
              'forumUserId': 'user-a',
              'handle': 'lin-an',
              'nickname': '林安',
            },
          };
        }
        if (path == '/api/v1/me/notifications') return {'items': <Object>[]};
        if (path == '/api/v1/me/posts') {
          return {
            'topics': [
              {
                'topicId': 221,
                'title': '退回的证明',
                'state': revisionRequests.isEmpty ? 'needs_revision' : 'pending',
                'version': revisionRequests.isEmpty ? 2 : 3,
                'reviewReason': '请补充关键假设。',
                'sourceMarkdown': '原稿含有公式 \$x^2+y^2\$。',
              },
            ],
            'replies': <Object>[],
          };
        }
        if (path.startsWith('/api/v1/discussions/221/revisions')) {
          revisionRequests.add(Map<String, dynamic>.from(json!));
          throw ApiException(503, '服务器已保存修订，但响应丢失。');
        }
        if (path.startsWith('/api/v1/me/submissions/revision/')) {
          statusQueries.add('$path $token');
          return {
            'found': true,
            'kind': 'revision',
            'topicId': 221,
            'postNumber': 1,
            'state': 'pending',
            'version': 3,
            'submissionId': 'topic-221',
          };
        }
        return {};
      },
    );

    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('login-button')));
    await tester.pumpAndSettle();
    expect(api.token, 'session-a');
    expect(paths, contains('/api/v1/me/posts'));
    final accountScroll = find.descendant(
      of: find.byType(AccountTab),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    await tester.scrollUntilVisible(find.byKey(const Key('load-my-posts')), 200, scrollable: accountScroll);
    expect(find.byKey(const Key('load-my-posts')), findsOneWidget);
    await tester.scrollUntilVisible(
      find.byKey(const Key('revise-topic-221')),
      40,
      scrollable: accountScroll,
    );
    expect(find.text('退回的证明'), findsOneWidget);
    expect(find.text('请补充关键假设。'), findsOneWidget);
    await Scrollable.ensureVisible(tester.element(find.byKey(const Key('revise-topic-221'))), alignment: 0.3);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('revise-topic-221')));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.byKey(const Key('revision-body')),
      300,
      scrollable: accountScroll,
    );

    expect(
      tester.widget<TextField>(find.byKey(const Key('revision-body'))).controller!.text,
      '原稿含有公式 \$x^2+y^2\$。',
    );
    await tester.enterText(
      find.byKey(const Key('revision-body')),
      '补上假设后的修订稿。',
    );
    await tester.scrollUntilVisible(
      find.byKey(const Key('submit-revision')),
      300,
      scrollable: accountScroll,
    );
    await tester.tap(find.byKey(const Key('submit-revision')));
    await tester.pumpAndSettle();
    expect(revisionRequests, hasLength(1));
    final intentId = revisionRequests.single['intentId'] as String;
    expect(revisionRequests.single['expectedVersion'], 2);
    expect(revisionRequests.single['sourceMarkdown'], '补上假设后的修订稿。');

    await tester.tap(find.byKey(const Key('submit-revision')));
    await tester.pumpAndSettle();

    expect(revisionRequests, hasLength(1));
    expect(statusQueries, hasLength(1));
    expect(
      statusQueries.single,
      contains('/api/v1/me/submissions/revision/$intentId'),
    );
    expect(statusQueries.single, endsWith('session-a'));
    final accountState = tester.state(find.byType(AccountTab)) as dynamic;
    expect(accountState.revisionWasSubmitted.value, isTrue);
    expect(accountState.revisionResultPending.value, isFalse);
    expect(accountState.myTopics.single['state'], 'pending');
  });

  testWidgets('shows my replies and opens the same floor', (tester) async {
    final paths = <String>[];
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        paths.add(path);
        if (path == '/api/v1/home') {
          return {
            'news': bundle.news,
            'topTopics': bundle.topTopics,
            'topicsState': 'ok',
          };
        }
        if (path == '/api/v1/auth/login') {
          return {
            'token': 'session-a',
            'user': {
              'forumUserId': 'user-a',
              'handle': 'lin-an',
              'nickname': '林安',
            },
          };
        }
        if (path == '/api/v1/me/notifications') return {'items': <Object>[]};
        if (path == '/api/v1/me/posts') {
          return {
            'topics': <Object>[],
            'replies': [
              {
                'topicId': 102,
                'postNumber': 3,
                'topicTitle': '隔离讨论标题',
                'state': 'published',
                'sourceMarkdown': '我在第三楼回应，并补充紧性假设。',
              },
            ],
          };
        }
        if (path == '/api/v1/discussions/102?postNumber=3') {
          return {
            'topic': {'id': 102, 'title': '隔离讨论标题'},
            'posts': [
              {
                'postNumber': 3,
                'state': 'published',
                'likeCount': 0,
                'sourceMarkdown': '我在第三楼回应，并补充紧性假设。',
              },
            ],
            'targetState': 'visible',
            'problemUids': <String>[],
          };
        }
        throw ApiException(404, '没有这个测试对象。');
      },
    );

    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('login-button')));
    await tester.pumpAndSettle();
    final accountScroll = find.descendant(
      of: find.byType(AccountTab),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    await tester.scrollUntilVisible(
      find.byKey(const Key('my-reply-102-3')),
      300,
      scrollable: accountScroll,
    );
    expect(find.textContaining('隔离讨论标题 · 第 3 楼'), findsOneWidget);
    await tester.tap(find.byKey(const Key('my-reply-102-3')));
    await tester.pumpAndSettle();

    expect(paths, contains('/api/v1/discussions/102?postNumber=3'));
    expect(find.byKey(const Key('post-3')), findsOneWidget);
    expect(find.text('我在第三楼回应，并补充紧性假设。'), findsWidgets);
  });

  testWidgets('account switch cancels stale post recovery and private list results', (tester) async {
    final proofStatus = Completer<Map<String, dynamic>>();
    final revisionStatus = Completer<Map<String, dynamic>>();
    final accountAList = Completer<Map<String, dynamic>>();
    final accountBList = Completer<Map<String, dynamic>>();
    final writes = <String>[];
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') {
          return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        }
        if (path.startsWith('/api/v1/me/submissions/topic/')) return proofStatus.future;
        if (path.startsWith('/api/v1/me/submissions/revision/')) return revisionStatus.future;
        if (path == '/api/v1/me/posts') return token == 'session-a' ? accountAList.future : accountBList.future;
        if (method == 'POST') writes.add('$path $token');
        return {};
      },
    )
      ..token = 'session-a'
      ..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.title.value.text = 'A 的证明';
    state.body.value.text = 'A 的证明正文';
    state.proofResultPending.value = true;
    state.revisionTopicId.value = 221;
    state.revisionExpectedVersion.value = 2;
    state.revisionBody.value.text = 'A 的退回稿';
    state.revisionResultPending.value = true;

    final proof = state.publish() as Future<void>;
    final revision = state.submitRevision() as Future<void>;
    final firstList = state.loadMyPosts() as Future<void>;
    api.token = 'session-b';
    api.user = {'forumUserId': 'user-b'};
    final secondList = state.loadMyPosts() as Future<void>;
    accountBList.complete({'topics': [{'topicId': 302, 'title': 'B 的主题'}], 'replies': <Object>[]});
    await secondList;
    proofStatus.complete({'found': false});
    revisionStatus.complete({'found': false});
    accountAList.complete({'topics': [{'topicId': 221, 'title': 'A 的主题'}], 'replies': <Object>[]});
    await Future.wait([proof, revision, firstList]);
    await tester.pump();

    expect(writes, isEmpty);
    expect(state.myTopics.single['title'], 'B 的主题');
    expect(state.proofResultPending.value, isTrue);
    expect(state.revisionResultPending.value, isTrue);
  });

  test('late auth responses do not replace a newer session', () async {
    final aLogin = Completer<Map<String, dynamic>>();
    final aLogout = Completer<Map<String, dynamic>>();
    final aClosure = Completer<Map<String, dynamic>>();
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/auth/login') {
          if (json!['email'] == 'a') return aLogin.future;
          return {'token': 'session-b', 'user': {'forumUserId': 'b'}};
        }
        if (path == '/api/v1/auth/logout') return aLogout.future;
        if (path == '/api/v1/account/closure') return aClosure.future;
        return {};
      },
    );
    final oldLogin = api.login('a', 'password');
    await api.login('b', 'password');
    aLogin.complete({'token': 'session-a', 'user': {'forumUserId': 'a'}});
    await oldLogin;
    expect(api.token, 'session-b');

    final logout = api.logout();
    await api.login('b', 'password');
    aLogout.complete({'ok': true, 'accountClosed': false});
    await logout;
    expect(api.token, 'session-b');

    final closure = api.closeAccount(email: 'a', password: 'password', confirmation: '确认', intentId: 'close-a');
    await api.login('b', 'password');
    aClosure.complete({'closureId': 'closure-a'});
    await closure;
    expect(api.token, 'session-b');
    expect(api.user!['forumUserId'], 'b');
  });

  testWidgets('late private notifications and reputation do not cross accounts', (tester) async {
    final oldNotifications = Completer<Map<String, dynamic>>();
    final oldReputation = Completer<Map<String, dynamic>>();
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/me/notifications') {
          if (token == 'session-a') return oldNotifications.future;
          return {'items': [{'id': 'b-notice', 'body': 'B 的通知'}]};
        }
        if (path == '/api/v1/me/reputation') {
          if (token == 'session-a') return oldReputation.future;
          return {'netPoints': 10, 'publicTrustLevel': 'normal', 'entries': [{'decisionId': 'b', 'reason': 'B 的理由'}]};
        }
        return {};
      },
    )
      ..token = 'session-a'
      ..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    final firstNotice = state.loadNotifications() as Future<void>;
    final firstReputation = state.loadReputation() as Future<void>;
    api.token = 'session-b';
    api.user = {'forumUserId': 'b'};
    await state.loadNotifications();
    await state.loadReputation();
    oldNotifications.complete({'items': [{'id': 'a-notice', 'body': 'A 的私密通知'}]});
    oldReputation.complete({'netPoints': 3, 'publicTrustLevel': 'low', 'entries': [{'decisionId': 'a', 'reason': 'A 的私密理由'}]});
    await Future.wait([firstNotice, firstReputation]);
    await tester.pump();
    expect(state.notifications.single['body'], 'B 的通知');
    expect(state.reputationEntries.single['reason'], 'B 的理由');
  });

  testWidgets('private reputation labels appeal states and unknown values', (tester) async {
    final states = <Object?>['none', 'open', 'upheld', 'reversed', 'adjusted', 'future', null];
    final labels = ['未提交', '待复核', '已维持原决定', '已撤销原决定', '已调整扣分', '状态待核对', '状态待核对'];
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') { return {'news': [], 'topTopics': []}; }
      if (path == '/api/v1/me/reputation') {
        return {
          'netPoints': 10, 'publicTrustLevel': '普通',
          'entries': [for (var i = 0; i < states.length; i++)
            {'decisionId': 'dec-$i', 'reason': '合成', 'pointsDelta': -3,
             'appealState': states[i], 'topicId': 102, 'postNumber': 2}],
        };
      }
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-reputation')), 400, scrollable: scroll);
    await tester.tap(find.byKey(const Key('load-reputation')));
    await tester.pumpAndSettle();
    for (var i = 0; i < states.length; i++) {
      // Keep each assertion tied to its own decision, even when the list virtualizes rows.
      final entry = find.byKey(Key('reputation-dec-$i'));
      await tester.scrollUntilVisible(entry, 100, scrollable: scroll);
      expect(find.descendant(of: entry, matching: find.textContaining('申诉 ${labels[i]} · 102/2')), findsOneWidget);
    }
  });

  testWidgets('private reputation shows the appeal review reason', (tester) async {
    final api = CommunityApi(origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
        if (path == '/api/v1/me/reputation') {
          return {'netPoints': 10, 'publicTrustLevel': '普通', 'entries': [
            {'decisionId': 'dec-reviewed', 'reason': '原处理', 'pointsDelta': -3,
             'appealState': 'reversed', 'topicId': 102, 'postNumber': 2, 'reviewReason': '复核撤销理由',
             'restrictionKind': 'posting', 'restrictionActive': false, 'expiresAt': '2099-01-01T00:00:00Z'},
            {'decisionId': 'dec-active', 'reason': '限制测试', 'pointsDelta': -1,
             'appealState': 'none', 'topicId': 102, 'postNumber': 4, 'restrictionKind': 'posting',
             'restrictionActive': true, 'expiresAt': null},
            {'decisionId': 'dec-adjusted', 'reason': '原扣分', 'pointsDelta': -3, 'effectivePointsDelta': -1,
             'appealState': 'adjusted', 'topicId': 102, 'postNumber': 2, 'reviewReason': '复核后减少扣分'}
          ]};
        }
        return {};
      });
    api.token = 'session-a';
    api.user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-reputation')), 400, scrollable: scroll);
    await tester.tap(find.byKey(const Key('load-reputation')));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('reputation-dec-reviewed')), 200, scrollable: scroll);
    expect(find.textContaining('复核理由：复核撤销理由'), findsOneWidget);
    expect(find.textContaining('本条发表限制已结束'), findsOneWidget);
    expect(find.textContaining('2099-01-01T00:00:00Z'), findsOneWidget);
    await tester.scrollUntilVisible(find.byKey(const Key('reputation-dec-active')), 200, scrollable: scroll);
    expect(find.textContaining('发表限制生效中'), findsOneWidget);
    await tester.scrollUntilVisible(find.byKey(const Key('reputation-dec-adjusted')), 200, scrollable: scroll);
    expect(find.textContaining('复核后本条分值：-1'), findsOneWidget);
  });

  testWidgets('switching and logging out clears private account data', (tester) async {
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/auth/login') return {'token': 'session-b', 'user': {'forumUserId': 'b', 'handle': 'bob', 'nickname': 'Bob'}};
        if (path == '/api/v1/me/notifications') return {'items': <Object>[]};
        if (path == '/api/v1/me/posts') return {'topics': <Object>[], 'replies': <Object>[]};
        if (path == '/api/v1/auth/logout') return {'ok': true, 'accountClosed': false};
        return {};
      },
    )
      ..token = 'session-a'
      ..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.notifications = [{'body': 'A private notification'}];
    state.reputationEntries = [{'reason': 'A private reason'}];
    state.netPoints = 5;
    state.appealReason.text = 'A appeal';
    await state.login();
    await tester.pumpAndSettle();
    expect(api.token, 'session-b');
    expect(state.notifications, isEmpty);
    expect(state.reputationEntries, isEmpty);
    expect(state.netPoints, isNull);
    expect(state.appealReason.text, isEmpty);
    state.notifications = [{'body': 'B private notification'}];
    state.reputationEntries = [{'reason': 'B private reason'}];
    await state.logout();
    await tester.pumpAndSettle();
    expect(api.token, isNull);
    expect(state.notifications, isEmpty);
    expect(state.reputationEntries, isEmpty);
    expect(state.nickname.text, isEmpty);
  });

  testWidgets('notification opens its floor and rechecks a withdrawn target', (tester) async {
    var read = false;
    var withdrawn = false;
    var reads = 0;
    final paths = <String>[];
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        paths.add('$method $path');
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/me/notifications') return {'items': [{'id': 'notice-1', 'body': '有人引用了你的回复', 'topicId': 102, 'postNumber': 3, 'read': read}]};
        if (path == '/api/v1/me/notifications/notice-1/read') {
          reads++;
          read = true;
          return {'id': 'notice-1', 'read': true};
        }
        if (path == '/api/v1/discussions/102?postNumber=3') {
          if (withdrawn) return {'topic': {'title': '讨论'}, 'posts': <Object>[], 'targetState': 'withdrawn', 'problemUids': <Object>[]};
          return bundle.discussion(102)!;
        }
        return {};
      },
    )
      ..token = 'session-a'
      ..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.loadNotifications();
    await tester.pumpAndSettle();
    final scroll = find.descendant(
      of: find.byType(AccountTab),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down),
    );
    await tester.scrollUntilVisible(find.byKey(const Key('notice-notice-1')), 300, scrollable: scroll.first);
    await Scrollable.ensureVisible(tester.element(find.byKey(const Key('notice-notice-1'))), alignment: 0.3);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('notice-notice-1')));
    await tester.pumpAndSettle();
    expect(reads, 1);
    expect(paths, contains('GET /api/v1/discussions/102?postNumber=3'));
    expect(find.byKey(const Key('post-3')), findsOneWidget);

    Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
    await tester.pumpAndSettle();
    expect(read, isTrue);
    withdrawn = true;
    await tester.scrollUntilVisible(find.byKey(const Key('notice-notice-1')), 300, scrollable: scroll.first);
    await Scrollable.ensureVisible(tester.element(find.byKey(const Key('notice-notice-1'))), alignment: 0.3);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('notice-notice-1')));
    await tester.pumpAndSettle();
    expect(find.text('这一楼已经撤下。'), findsOneWidget);
    expect(find.byKey(const Key('post-3')), findsNothing);
    expect(find.byKey(const Key('quote-floor')), findsNothing);
  });

  testWidgets('account switch during notification read prevents old navigation', (tester) async {
    final marked = Completer<Map<String, dynamic>>();
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path.endsWith('/read')) return marked.future;
        return {};
      },
    )
      ..token = 'session-a'
      ..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.notifications = <Map<String, dynamic>>[{'id': 'notice-1', 'body': '测试通知', 'topicId': 102, 'postNumber': 3}];
    final open = state.openNotification({'id': 'notice-1', 'topicId': 102, 'postNumber': 3}) as Future<void>;
    api.token = 'session-b';
    api.user = {'forumUserId': 'user-b'};
    marked.complete({'read': true});
    await open;
    await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsNothing);
  });

  testWidgets('deep floor opens at its content in a long discussion', (tester) async {
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=78') {
          return {
            'topic': {'title': '长讨论'},
            'posts': [for (var i = 1; i <= 100; i++) {'postNumber': i, 'sourceMarkdown': i == 78 ? '第 78 楼的目标正文，公式：\$\$x^2+y^2\$\$' : '第 $i 楼的正文'}],
            'targetState': 'visible',
            'problemUids': <String>[],
          };
        }
        return {};
      },
    );
    for (final width in [360.0, 768.0, 1440.0]) {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = Size(width, 800);
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 78, api: api);
      await tester.pumpAndSettle();
      final located = find.byKey(const Key('post-78'));
      expect(located, findsOneWidget);
      expect(find.text('定位：第 78 楼（正文可滚动）'), findsOneWidget);
      final bounds = tester.getRect(located);
      expect(bounds.top, greaterThanOrEqualTo(0));
      expect(bounds.top, lessThan(800));
      expect(find.textContaining('第 78 楼的目标正文'), findsWidgets);
      Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
      await tester.pumpAndSettle();
    }
    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
  });

  testWidgets('withdrawn discussion does not show fixture content', (
    tester,
  ) async {
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') {
          return {
            'news': bundle.news,
            'topTopics': bundle.topTopics,
            'topicsState': 'ok',
          };
        }
        throw ApiException(404, '这个讨论已经撤下或不存在。');
      },
    );
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    expect(find.text('这个讨论已经撤下或不存在。'), findsOneWidget);
    expect(find.byKey(const Key('post-3')), findsNothing);
    expect(find.byKey(const Key('quote-floor')), findsNothing);
  });

  testWidgets('withdrawn floor cannot be quoted, liked, or reported', (
    tester,
  ) async {
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') {
          return {
            'news': bundle.news,
            'topTopics': bundle.topTopics,
            'topicsState': 'ok',
          };
        }
        return {
          'topic': {'id': 102, 'title': '讨论 102'},
          'posts': [],
          'targetPostNumber': 3,
          'targetState': 'withdrawn',
          'problemUids': ['Q-B'],
        };
      },
    );
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    expect(find.text('这一楼已经撤下。'), findsOneWidget);
    expect(find.byKey(const Key('quote-floor')), findsNothing);
    expect(find.byKey(const Key('like-floor')), findsNothing);
    expect(find.byKey(const Key('report-floor')), findsNothing);
  });

  testWidgets('quote retry queries the existing reply before posting again', (
    tester,
  ) async {
    var statusQueries = 0;
    var replyWrites = 0;
    final sent = <Map<String, dynamic>>[];
    final api =
        CommunityApi(
            origin: 'http://127.0.0.1',
            send: (method, path, json, token) async {
              if (path == '/api/v1/home') {
                return {
                  'news': bundle.news,
                  'topTopics': bundle.topTopics,
                  'topicsState': 'ok',
                };
              }
              if (path == '/api/v1/discussions/102?postNumber=3') {
                return bundle.discussion(102)!;
              }
              if (path.startsWith('/api/v1/me/submissions/reply/')) {
                statusQueries += 1;
                return {
                  'found': true,
                  'kind': 'reply',
                  'topicId': 102,
                  'postNumber': 8,
                  'state': 'published',
                  'version': 1,
                  'submissionId': 'post-208',
                };
              }
              if (path == '/api/v1/discussions/102/replies' &&
                  method == 'POST') {
                replyWrites += 1;
                sent.add(Map<String, dynamic>.from(json!));
                if (replyWrites == 1) {
                  throw ApiException(503, '服务器已写入，但响应丢失。');
                }
                return {'topicId': 102, 'postNumber': 9, 'state': 'pending'};
              }
              return {};
            },
          )
          ..token = 'session-a'
          ..user = {'forumUserId': 17, 'handle': 'lin-an'};

    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('quote-floor')));
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '这是我写的数学问题。');
    await tester.ensureVisible(find.byKey(const Key('submit-quote')));
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).enabled, isFalse);
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    expect(statusQueries, 1);
    expect(replyWrites, 1);
    expect(sent.first['sourceMarkdown'], '这是我写的数学问题。');
    expect((sent.first['quoteRef'] as Map)['excerpt'], isNotEmpty);

    final discussionScroll = find.descendant(
      of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate(
        (widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    await tester.drag(discussionScroll.first, const Offset(0, 1000));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('quote-floor')));
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '同一楼的另一条回复。');
    await tester.ensureVisible(find.byKey(const Key('submit-quote')));
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    expect(replyWrites, 2);
    expect(sent[1]['sourceMarkdown'], '同一楼的另一条回复。');
    expect(sent[1]['intentId'], isNot(sent[0]['intentId']));
    expect(find.text('回复已提交，等待审核。'), findsOneWidget);
  });

  testWidgets('restored reply cannot replay under a different account', (
    tester,
  ) async {
    final pendingStatus = Completer<Map<String, dynamic>>();
    final writes = <Map<String, dynamic>>[];
    var statusRequests = 0;
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') {
          return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        }
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path.startsWith('/api/v1/me/submissions/reply/')) {
          statusRequests++;
          return pendingStatus.future;
        }
        if (path == '/api/v1/discussions/102/replies') {
          writes.add({...json!, 'requestToken': token});
          if (writes.length == 1) throw ApiException(503, '回复结果未知。');
          return {'state': 'published', 'postNumber': 12};
        }
        return {};
      },
    )
      ..token = 'session-a'
      ..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '只属于用户 A 的草稿');
    final discussionScroll = find.descendant(
      of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) =>
          widget is Scrollable && widget.axisDirection == AxisDirection.down),
    ).first;
    await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: discussionScroll);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    expect(writes, hasLength(1));
    final intent = writes.single['intentId'];

    await tester.restartAndRestore();
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('quote-body')), -100, scrollable: discussionScroll);
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).controller!.text, '只属于用户 A 的草稿');
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).enabled, isFalse);
    await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: discussionScroll);
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pump();
    expect(statusRequests, 1);
    api.token = 'session-b';
    api.user = {'forumUserId': 'user-b'};
    pendingStatus.complete({'found': false});
    await tester.pumpAndSettle();
    expect(writes, hasLength(1));
    expect(find.byKey(const Key('quote-body')), findsNothing);

    api.token = 'session-a';
    api.user = {'forumUserId': 'user-a'};
    tester.element(find.byType(DiscussionPage)).markNeedsBuild();
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    expect(state.replyBody.value.text, '只属于用户 A 的草稿');
    expect(state.replyPending.value, isTrue);
    expect(state.replyIntent.value, intent);
    await state.submitReply();
    await tester.pumpAndSettle();
    expect(writes, hasLength(2));
    expect(writes[1]['requestToken'], 'session-a');
    expect(writes[1]['intentId'], intent);
    expect(writes[1]['sourceMarkdown'], '只属于用户 A 的草稿');
  });

  testWidgets('reply drafts are separated by account and server origin', (tester) async {
    Future<Map<String, dynamic>> send(String method, String path, Map<String, dynamic>? json, String? token) async {
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      if (path == '/api/v1/discussions/102/replies') throw ApiException(503, '结果未知');
      return {};
    }
    final a = CommunityApi(origin: 'http://a.example', send: send)
      ..token = 'a'..user = {'forumUserId': 'same'};
    final b = CommunityApi(origin: 'http://b.example', send: send)
      ..token = 'b'..user = {'forumUserId': 'same'};
    Widget page(CommunityApi api) => MaterialApp(
      restorationScopeId: 'root',
      home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api),
    );
    await tester.pumpWidget(page(a));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('quote-floor')));
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '服务 A 的回复');
    await tester.ensureVisible(find.byKey(const Key('submit-quote')));
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    final beforeRestore = tester.state(find.byType(DiscussionPage)) as dynamic;
    final intent = beforeRestore.replyIntent.value;
    expect(beforeRestore.replyPending.value, isTrue);
    await tester.pumpWidget(page(b));
    await tester.pumpAndSettle();
    expect(find.text('服务 A 的回复'), findsNothing);
    expect(find.byKey(const Key('quote-body')), findsNothing);
    await tester.ensureVisible(find.byKey(const Key('quote-floor')));
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '服务 B 的草稿');
    await tester.pumpAndSettle();
    await tester.restartAndRestore();
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    expect(state.replyBody.value.text, '服务 B 的草稿');
    await tester.pumpWidget(page(a));
    await tester.pumpAndSettle();
    expect(state.replyBody.value.text, '服务 A 的回复');
    expect(state.replyIntent.value, intent);
    expect(state.replyPending.value, isTrue);
    await tester.pumpWidget(page(b));
    await tester.pumpAndSettle();
    expect(state.replyBody.value.text, '服务 B 的草稿');
  });

  testWidgets('late reply failure cannot unlock a different account submission', (tester) async {
    final old = Completer<Map<String, dynamic>>();
    final current = Completer<Map<String, dynamic>>();
    var writes = 0;
    final api = CommunityApi(origin: 'http://a.example', send: (method, path, json, token) {
      if (path == '/api/v1/discussions/102?postNumber=3') return Future.value(bundle.discussion(102)!);
      if (path == '/api/v1/discussions/102/replies') return (++writes == 1 ? old : current).future;
      return Future.value({});
    })..token = 'a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(MaterialApp(restorationScopeId: 'root',
      home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api)));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('quote-floor')));
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '用户 A');
    await tester.ensureVisible(find.byKey(const Key('submit-quote')));
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pump();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    final aIntent = state.replyIntent.value;
    api.token = 'b';
    api.user = {'forumUserId': 'b'};
    tester.element(find.byType(DiscussionPage)).markNeedsBuild();
    await tester.pumpAndSettle();
    final discussionScroll = find.descendant(
      of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down),
    ).first;
    await tester.drag(discussionScroll, const Offset(0, 1000));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('quote-floor')));
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '用户 B');
    await tester.ensureVisible(find.byKey(const Key('submit-quote')));
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pump();
    expect(writes, 2);
    old.completeError(ApiException(400, '旧请求失败'));
    await tester.pump();
    expect(state.submittingReply, isTrue);
    expect(state.replyPending.value, isTrue);
    expect(state.replyBody.value.text, '用户 B');
    current.complete({'state': 'pending', 'postNumber': 9});
    await tester.pumpAndSettle();
    api.token = 'a';
    api.user = {'forumUserId': 'a'};
    tester.element(find.byType(DiscussionPage)).markNeedsBuild();
    await tester.pumpAndSettle();
    expect(state.replyBody.value.text, '用户 A');
    expect(state.replyPending.value, isTrue);
    expect(state.replyIntent.value, aIntent);
  });

  testWidgets('legacy reply needs explicit confirmation before recovery', (tester) async {
    final api = CommunityApi(origin: 'http://a.example', send: (method, path, json, token) async {
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      return {};
    })..token = 'a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(MaterialApp(restorationScopeId: 'root',
      home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api)));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    state.replyOwner.value = 'a';
    state.replyOrigin.value = null;
    state.replyBody.value.text = '旧版待确认内容';
    state.replyIntent.value = 'legacy-intent';
    state.replyPending.value = true;
    state.replyOpen.value = true;
    tester.element(find.byType(DiscussionPage)).markNeedsBuild();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('quote-body')), findsNothing);
    await tester.ensureVisible(find.text('恢复旧版待确认回复'));
    await tester.tap(find.text('恢复旧版待确认回复'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('取消'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('quote-body')), findsNothing);
    await tester.tap(find.text('恢复旧版待确认回复'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认恢复'));
    await tester.pumpAndSettle();
    expect(state.replyBody.value.text, '旧版待确认内容');
    expect(state.replyIntent.value, 'legacy-intent');
    expect(state.replyPending.value, isTrue);
    expect(state.replyOrigin.value, 'http://a.example');
  });

  testWidgets('damaged saved replies remain untouched until explicit deletion', (tester) async {
    final api = CommunityApi(origin: 'http://a.example', send: (method, path, json, token) async {
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      return {};
    })..token = 'a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(MaterialApp(restorationScopeId: 'root',
      home: DiscussionPage(bundle: bundle, topicId: 102, postNumber: 3, api: api)));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    state.savedReplyDrafts.value = '{broken';
    api.token = 'b';
    api.user = {'forumUserId': 'b'};
    tester.element(find.byType(DiscussionPage)).markNeedsBuild();
    await tester.pumpAndSettle();
    expect(state.savedReplyDrafts.value, '{broken');
    await tester.ensureVisible(find.byKey(const Key('discard-saved-replies')));
    await tester.tap(find.byKey(const Key('discard-saved-replies')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('取消'));
    await tester.pumpAndSettle();
    expect(state.savedReplyDrafts.value, '{broken');
    await tester.tap(find.byKey(const Key('discard-saved-replies')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认清除'));
    await tester.pumpAndSettle();
    expect(state.savedReplyDrafts.value, '[]');
    final discussionScroll = find.descendant(
      of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down),
    ).first;
    await tester.drag(discussionScroll, const Offset(0, 1000));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('quote-floor')));
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('quote-body')), findsOneWidget);
  });

  testWidgets('uncertain report retries the same content and intent', (tester) async {
    final reports = <Map<String, dynamic>>[];
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      reportStore: _MemoryReportStore(),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path.startsWith('/api/v1/me/submissions/report/')) return {'found': false};
        if (path == '/api/v1/reports') {
          reports.add(Map<String, dynamic>.from(json!));
          if (reports.length == 1) throw ApiException(503, '响应丢失。');
          return {'reportId': 'rep-1', 'state': 'open', 'pointsChanged': false};
        }
        return {};
      },
    )
      ..token = 'session-a'
      ..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '这是一条广告。');
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled, isFalse);
    expect(find.text('重试举报'), findsOneWidget);
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    expect(reports, hasLength(2));
    expect(reports[1], reports[0]);
    expect(find.text('已受理 rep-1。风评没有因此变化。'), findsOneWidget);
  });

  testWidgets('reopened report confirms receipt without sending it twice', (tester) async {
    var posts = 0;
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      reportStore: _MemoryReportStore(),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/reports') { posts++; throw ApiException(503, '响应丢失。'); }
        if (path.startsWith('/api/v1/me/submissions/report/')) return {'found': true, 'reportId': 'rep-recovered'};
        return {};
      },
    )..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '恢复举报的说明');
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('关闭'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '恢复举报的说明');
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled, isFalse);
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    expect(posts, 1);
    expect(find.text('已受理 rep-recovered。风评没有因此变化。'), findsOneWidget);
  });

  testWidgets('discarding a pending report requires confirmation and preserves newer data', (tester) async {
    final store = _MemoryReportStore();
    final key = store.key('http://127.0.0.1', 'user-a', 102, 3);
    store.records[key] = {'topicId': 102, 'postNumber': 3, 'intentId': 'old', 'ruleCode': 'spam', 'note': '旧举报'};
    final api = CommunityApi(origin: 'http://127.0.0.1', reportStore: store,
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path.startsWith('/api/v1/me/submissions/report/')) return {'found': false};
        if (path == '/api/v1/reports') throw ApiException(422, '楼层不可举报。');
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    expect(find.textContaining('楼层不可举报'), findsOneWidget);
    await tester.tap(find.byKey(const Key('discard-report')));
    await tester.pumpAndSettle();
    expect(find.textContaining('可能产生重复举报'), findsOneWidget);
    await tester.tap(find.text('取消'));
    await tester.pumpAndSettle();
    expect(store.records[key]!['intentId'], 'old');
    await tester.tap(find.byKey(const Key('discard-report')));
    await tester.pumpAndSettle();
    store.records[key] = {'topicId': 102, 'postNumber': 3, 'intentId': 'new', 'ruleCode': 'spam', 'note': '新举报'};
    await tester.tap(find.text('清除记录'));
    await tester.pumpAndSettle();
    expect(store.records[key]!['intentId'], 'new');
    expect(find.textContaining('记录已变化'), findsOneWidget);
    await tester.tap(find.byKey(const Key('discard-report')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('清除记录'));
    await tester.pumpAndSettle();
    expect(store.records, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '');
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled, isTrue);
  });

  testWidgets('damaged report can be cleared only after explicit confirmation', (tester) async {
    final store = _MemoryReportStore();
    final key = store.key('http://127.0.0.1', 'user-a', 102, 3);
    store.records[key] = {'corrupt': true};
    final api = CommunityApi(origin: 'http://127.0.0.1', reportStore: store,
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    expect(find.text('本机举报记录已损坏，无法确认上次结果。'), findsOneWidget);
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled, isFalse);
    await tester.tap(find.byKey(const Key('discard-report')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('清除记录'));
    await tester.pumpAndSettle();
    expect(store.records, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled, isTrue);
  });

  testWidgets('failed report storage prevents sending and switching accounts hides the old note', (tester) async {
    final store = _MemoryReportStore()..failSave = true;
    final reply = Completer<Map<String, dynamic>>();
    var posts = 0;
    final api = CommunityApi(origin: 'http://127.0.0.1', reportStore: store,
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/reports') { posts++; return reply.future; }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '用户 A 的举报说明');
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    expect(posts, 0);
    expect(find.text('无法保存待确认记录，举报尚未发送。请检查本机存储。'), findsOneWidget);
    store.failSave = false;
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pump();
    expect(posts, 1);
    api.token = 'session-b';
    api.user = {'forumUserId': 'user-b'};
    reply.complete({'reportId': 'rep-a'});
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '');
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled, isFalse);
    expect(store.records.values.single['note'], '用户 A 的举报说明');
  });

  testWidgets('withdrawn live news does not show fixture content', (
    tester,
  ) async {
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') {
          return {
            'news': bundle.news,
            'topTopics': bundle.topTopics,
            'topicsState': 'ok',
          };
        }
        throw ApiException(404, '这篇内容已经撤下或不存在。');
      },
    );
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    expect(find.text('这篇内容已经撤下或不存在。'), findsOneWidget);
    expect(find.text('学院简讯：数论讨论进入第三楼'), findsNothing);
    expect(find.byKey(const Key('open-floor')), findsNothing);
  });

  testWidgets('live problem and source keep the server ids and return path', (
    tester,
  ) async {
    final paths = <String>[];
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      send: (method, path, json, token) async {
        paths.add(path);
        if (path == '/api/v1/home') {
          return {
            'news': bundle.news,
            'topTopics': bundle.topTopics,
            'topicsState': 'ok',
          };
        }
        if (path == '/api/v1/problems/Q-A') {
          return {
            'problemUid': 'Q-A',
            'title': '服务端问题标题',
            'statement': '服务端陈述',
            'assumptions': '紧性假设',
            'overallStatusLabel': '当前状态待核验',
            'events': [
              {
                'id': 'E1',
                'occurredOn': '2024',
                'datePrecision': 'year',
                'scope': 'overall',
                'verificationStatus': 'submitted',
              },
            ],
            'sources': [
              {'id': 'source-01', 'title': '服务端来源标题', 'locator': '第 2 节'},
            ],
            'discussions': [
              {'topicId': 102, 'postNumber': 3},
            ],
          };
        }
        if (path == '/api/v1/sources/source-01') {
          return {
            'id': 'source-01',
            'title': '服务端来源标题',
            'locator': '第 2 节',
            'note': '来源核验说明',
          };
        }
        if (path == '/api/v1/discussions/102?postNumber=3') {
          return bundle.discussion(102)!;
        }
        throw ApiException(404, '没有这个公开内容。');
      },
    );
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-problem')));
    await tester.pumpAndSettle();
    expect(find.text('服务端问题标题'), findsOneWidget);
    expect(find.textContaining('2024（只记年份）'), findsOneWidget);
    await tester.tap(find.byKey(const Key('source-source-01')));
    await tester.pumpAndSettle();
    expect(find.text('来源核验说明'), findsOneWidget);
    expect(paths, contains('/api/v1/sources/source-01'));
    Navigator.of(tester.element(find.byType(SourcePage))).pop();
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('back-floor')));
    await tester.pumpAndSettle();
    expect(paths, contains('/api/v1/discussions/102?postNumber=3'));
    expect(
      paths
          .where((path) => path == '/api/v1/discussions/102?postNumber=3')
          .length,
      2,
    );
  });

  testWidgets(
    'live community page uses the server topic list and empty state',
    (tester) async {
      final paths = <String>[];
      final api = CommunityApi(
        origin: 'http://127.0.0.1',
        send: (method, path, json, token) async {
          paths.add(path);
          if (path == '/api/v1/home') {
            return {
              'news': bundle.news,
              'topTopics': bundle.topTopics,
              'topicsState': 'ok',
            };
          }
          if (path == '/api/v1/communities') {
            return bundle.raw['communities'] as Map<String, dynamic>;
          }
          if (path == '/api/v1/communities/empty-seminar') {
            return bundle.raw['emptyCommunity'] as Map<String, dynamic>;
          }
          throw ApiException(404, '专题不存在。');
        },
      );
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      await tester.tap(find.text('社区'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('community-empty-seminar')));
      await tester.pumpAndSettle();
      expect(find.text('这个专题还没有公开主题。'), findsOneWidget);
      expect(paths, contains('/api/v1/communities/empty-seminar'));
    },
  );

  testWidgets('inline code formula delimiters remain literal', (tester) async {
    final discussion = bundle.raw['discussion102'] as Map<String, dynamic>;
    final posts = discussion['posts'] as List;
    final post = posts.cast<Map<String, dynamic>>().firstWhere((item) => item['postNumber'] == 3);
    post.remove('blocks');
    post['sourceMarkdown'] = '代码 `\$\$x^2\$\$` 是例子。\n\n\$\$y^2\$\$\n\n```tex\n\$\$z^2\$\$\n```';
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(find.textContaining('代码 `\$\$x^2\$\$` 是例子'), findsOneWidget);
    expect(find.byKey(const Key('math-display-0')), findsOneWidget);
    expect(find.byKey(const Key('formula-block-0')), findsOneWidget);
    expect(find.byKey(const Key('formula-block-1')), findsNothing);
    expect(find.textContaining('\$\$z^2\$\$'), findsOneWidget);
  });

  testWidgets('discussion renders inline and display math with source access and fallback', (tester) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('math-inline-0')), findsOneWidget);
    expect(find.byKey(const Key('math-display-0')), findsOneWidget);
    expect(find.byType(Math), findsAtLeastNWidgets(2));
    expect(find.text('点按公式可查看、复制源码。'), findsOneWidget);
    expect(find.textContaining(r'\badcommand{x}'), findsOneWidget);
    expect(find.textContaining(r'$100'), findsOneWidget);
    final formulaWidth = tester.getSize(find.byKey(const Key('formula-block-0'))).width;
    expect(formulaWidth, lessThanOrEqualTo(tester.view.physicalSize.width / tester.view.devicePixelRatio));
    final sourceControl = find.byKey(const Key('math-source-display-0'));
    await tester.ensureVisible(sourceControl);
    await tester.tapAt(tester.getTopLeft(sourceControl) + const Offset(12, 12));
    await tester.pumpAndSettle();
    expect(find.byType(SelectableText), findsWidgets);
    expect(find.textContaining('pmatrix'), findsOneWidget);
  });

  testWidgets('inline math delimiter inside code stays literal', (tester) async {
    final discussion = bundle.raw['discussion102'] as Map<String, dynamic>;
    final post = (discussion['posts'] as List).cast<Map<String, dynamic>>().firstWhere((item) => item['postNumber'] == 3);
    post.remove('blocks');
    post['sourceMarkdown'] = r'代码 `\(x\)` 后面 \(y\) 和 $100。';
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(find.textContaining(r'代码 `\(x\)` 后面'), findsOneWidget);
    expect(find.byKey(const Key('math-inline-0')), findsOneWidget);
    expect(find.byKey(const Key('math-inline-1')), findsNothing);
  });

  testWidgets('discussion uses server blocks for code and formulas', (tester) async {
    final discussion = bundle.raw['discussion102'] as Map<String, dynamic>;
    final post = (discussion['posts'] as List).cast<Map<String, dynamic>>().firstWhere((item) => item['postNumber'] == 3);
    post['sourceMarkdown'] = r'旧来源 $$wrong$$';
    post['blocks'] = [
      {'type': 'paragraph', 'inlines': [
        {'type': 'text', 'text': '金额 \$100，公式 '}, {'type': 'formula', 'text': 'x^2'},
        {'type': 'link', 'text': '来源', 'href': '/sources/source-01'}]},
      {'type': 'code', 'text': 'x^2'},
      {'type': 'formula', 'display': true, 'text': 'y^2'},
    ];
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('math-inline-0')), findsOneWidget);
    expect(find.byKey(const Key('math-display-0')), findsOneWidget);
    expect(find.textContaining('/sources/source-01'), findsOneWidget);
    expect(find.text('x^2'), findsOneWidget);
    expect(find.textContaining('wrong'), findsNothing);
  });

  testWidgets('body source link rechecks target and returns to the original floor', (tester) async {
    var floorWithdrawn = false;
    var floorReads = 0;
    final post = <String, dynamic>{
      'postNumber': 1, 'sourceMarkdown': '合成来源', 'likeCount': 0,
      'author': {'handle': 'lin-an', 'nickname': '林安'},
      'blocks': [
        {'type': 'paragraph', 'inlines': [
          {'type': 'link', 'text': '合成来源', 'href': '/sources/source-01'},
          {'type': 'link', 'text': '不安全', 'href': 'javascript:alert(1)'}
        ]}
      ]
    };
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': [], 'topTopics': []};
      if (path == '/api/v1/discussions/102?postNumber=1') {
        floorReads++;
        return {'topic': {'title': '测试讨论'}, 'posts': floorWithdrawn ? [] : [post],
          'targetPostNumber': 1, 'targetState': floorWithdrawn ? 'withdrawn' : 'visible', 'problemUids': []};
      }
      if (path == '/api/v1/sources/source-01') throw ApiException(404, '来源已经撤下。');
      throw ApiException(404, '不存在。');
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 1, api: api);
    await tester.pumpAndSettle();
    expect(find.text('打开：合成来源'), findsOneWidget);
    expect(find.text('打开：不安全'), findsNothing);
    await tester.tap(find.text('打开：合成来源'));
    await tester.pumpAndSettle();
    expect(find.text('来源已经撤下。'), findsOneWidget);
    floorWithdrawn = true;
    Navigator.of(tester.element(find.byType(SourcePage))).pop();
    await tester.pumpAndSettle();
    expect(floorReads, 2);
    expect(find.text('这一楼已经撤下。'), findsOneWidget);
    expect(find.text('打开：合成来源'), findsNothing);
  });

  testWidgets('body links open supported targets and copy external addresses', (tester) async {
    final discussion = bundle.raw['discussion102'] as Map<String, dynamic>;
    final post = (discussion['posts'] as List).cast<Map<String, dynamic>>().firstWhere((item) => item['postNumber'] == 1);
    post['sourceMarkdown'] = '链接';
    post['blocks'] = [
      {'type': 'paragraph', 'inlines': [
        {'type': 'link', 'text': '问题', 'href': '/problems/Q-A'},
        {'type': 'link', 'text': '楼层', 'href': '/discussions/102?postNumber=3#post-3'},
        {'type': 'link', 'text': '新闻', 'href': '/news/news-demo-01'},
        {'type': 'link', 'text': '论文', 'href': 'https://example.org/paper'},
        {'type': 'link', 'text': '无效', 'href': '//evil.example/x'},
        {'type': 'link', 'text': '错楼', 'href': '/discussions/102?postNumber=3#post-4'},
        {'type': 'link', 'text': '越界', 'href': '/discussions/9007199254740992#post-1'},
        {'type': 'link', 'text': '伪装', 'href': 'https://good.example@evil.example/x'},
      ]}
    ];
    String? copied;
    final messenger = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData') copied = (call.arguments as Map)['text'] as String?;
      return null;
    });
    addTearDown(() => messenger.setMockMethodCallHandler(SystemChannels.platform, null));
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 1);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('打开：问题'));
    await tester.tap(find.text('打开：问题'));
    await tester.pumpAndSettle();
    expect(find.byType(ProblemPage), findsOneWidget);
    Navigator.of(tester.element(find.byType(ProblemPage))).pop();
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('打开：楼层'));
    await tester.tap(find.text('打开：楼层'));
    await tester.pumpAndSettle();
    expect(tester.widget<DiscussionPage>(find.byType(DiscussionPage).last).postNumber, 3);
    Navigator.of(tester.element(find.byType(DiscussionPage).last)).pop();
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('打开：新闻'));
    await tester.tap(find.text('打开：新闻'));
    await tester.pumpAndSettle();
    expect(find.byType(NewsPage), findsOneWidget);
    Navigator.of(tester.element(find.byType(NewsPage))).pop();
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('复制链接：论文'));
    await tester.tap(find.text('复制链接：论文'));
    await tester.pumpAndSettle();
    expect(copied, 'https://example.org/paper');
    ScaffoldMessenger.of(tester.element(find.byType(DiscussionPage))).hideCurrentSnackBar();
    messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData') throw PlatformException(code: 'unavailable');
      return null;
    });
    await tester.tap(find.text('复制链接：论文'));
    await tester.pumpAndSettle();
    expect(find.text('复制链接失败，请重试。'), findsOneWidget);
    expect(find.text('打开：无效'), findsNothing);
    expect(find.text('打开：错楼'), findsNothing);
    expect(find.text('打开：越界'), findsNothing);
    expect(find.text('复制链接：伪装'), findsNothing);
  });

  testWidgets('unknown discussion blocks fall back to source text', (tester) async {
    final discussion = bundle.raw['discussion102'] as Map<String, dynamic>;
    final post = (discussion['posts'] as List).cast<Map<String, dynamic>>().firstWhere((item) => item['postNumber'] == 3);
    post['sourceMarkdown'] = '保留原文 \$\$y^2\$\$';
    post['blocks'] = [{'type': 'new-kind', 'text': '不支持'}];
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(find.textContaining('保留原文'), findsOneWidget);
    expect(find.byKey(const Key('math-display-0')), findsOneWidget);
  });

  testWidgets('news reaches floor 3, the problem, the source, and back', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('post-3')), findsOneWidget);
    expect(find.byKey(const Key('math-display-0')), findsOneWidget);
    final formulaWidth = tester
        .getSize(find.byKey(const Key('formula-block-0')))
        .width;
    final viewportWidth =
        tester.view.physicalSize.width / tester.view.devicePixelRatio;
    expect(formulaWidth, lessThanOrEqualTo(viewportWidth));
    expect(find.textContaining('\$100'), findsOneWidget);

    await tester.tap(find.byKey(const Key('open-problem')));
    await tester.pumpAndSettle();
    expect(find.text('当前状态待核验'), findsOneWidget);
    expect(find.textContaining('2024（只记年份）'), findsOneWidget);

    await tester.tap(find.byKey(const Key('source-source-01')));
    await tester.pumpAndSettle();
    expect(find.text('合成讲义：紧性假设笔记'), findsOneWidget);
    Navigator.of(tester.element(find.byType(SourcePage))).pop();
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('back-floor')));
    await tester.tap(find.byKey(const Key('back-floor')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('post-3')), findsOneWidget);
  });

  testWidgets('search, empty community, and missing discussion', (
    WidgetTester tester,
  ) async {
    await tester.pumpWidget(CommunityApp(bundle: bundle));
    await tester.tap(find.byKey(const Key('open-search')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('search-box')), '数论');
    await tester.tap(find.byKey(const Key('run-search')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('hit-Q-A')), findsOneWidget);

    Navigator.of(tester.element(find.byType(SearchPage))).pop();
    await tester.pumpAndSettle();
    await tester.tap(find.text('社区'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('community-empty-seminar')));
    await tester.pumpAndSettle();
    expect(find.text('这个专题还没有公开主题。'), findsOneWidget);

    Navigator.of(tester.element(find.text('这个专题还没有公开主题。'))).pop();
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 999, 3);
    await tester.pumpAndSettle();
    expect(find.text('这个讨论已经撤下或不存在。'), findsOneWidget);
  });

  testWidgets('report, block, logout, and closure use different actions', (
    WidgetTester tester,
  ) async {
    final calls = <String>[];
    Map<String, dynamic>? reportPayload;
    final api = CommunityApi(
      origin: 'http://127.0.0.1',
      reportStore: _MemoryReportStore(),
      send: (method, path, json, token) async {
        calls.add('$method $path');
        if (path == '/api/v1/home') {
          return {
            'news': bundle.news,
            'topTopics': bundle.topTopics,
            'topicsState': 'ok',
          };
        }
        if (path.startsWith('/api/v1/news/')) {
          final slug = path.split('/').last;
          final item = bundle.news.firstWhere((row) => row['slug'] == slug);
          return {
            ...item,
            'body': item['summary'],
            'byline': '合成编辑',
            'sourceUrl': 'https://example.test/source',
            'problemUids': slug == 'news-demo-01' ? ['Q-A'] : <String>[],
            'discussion': slug == 'news-demo-01'
                ? {'topicId': 102, 'postNumber': 3}
                : null,
          };
        }
        if (path.endsWith('/like')) {
          return {'liked': true, 'likeCount': 1};
        }
        if (path.startsWith('/api/v1/discussions/')) {
          return bundle.discussion(102)!;
        }
        if (path == '/api/v1/reports') {
          reportPayload = json;
          return {
            'reportId': 'rep-widget',
            'pointsChanged': false,
            'state': 'open',
          };
        }
        if (path.startsWith('/api/v1/me/blocks/')) {
          return {'handle': path.split('/').last, 'blocked': method == 'PUT'};
        }
        if (path == '/api/v1/me/reputation') {
          return {
            'netPoints': 7,
            'publicTrustLevel': 'member',
            'entries': [
              {
                'decisionId': 'dec-widget',
                'reason': '测试扣分',
                'pointsDelta': -3,
                'appealState': 'none',
                'topicId': 102,
                'postNumber': 2,
              },
            ],
          };
        }
        if (path == '/api/v1/me/appeals') {
          return {'appealId': 'apl-widget', 'state': 'open', 'duplicate': false};
        }
        if (path == '/api/v1/auth/logout') {
          return {'ok': true, 'accountClosed': false};
        }
        if (path == '/api/v1/account/closure') {
          return {
            'closureId': 'cls-widget',
            'duplicate': false,
            'wechatUnbindOnly': false,
          };
        }
        return {};
      },
    );
    api.token = 'session-token';
    api.user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    expect(calls, contains('GET /api/v1/home'));
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(
      calls.any((call) => call.contains('/api/v1/discussions/102')),
      isTrue,
    );
    await tester.ensureVisible(find.byKey(const Key('like-floor')));
    await tester.tap(find.byKey(const Key('like-floor')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    expect(calls, isNot(contains('POST /api/v1/reports')));
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    expect(find.text('请选择举报原因并填写说明。'), findsOneWidget);
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '重复张贴无关广告。');
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    expect(reportPayload!['ruleCode'], 'spam');
    expect(reportPayload!['note'], '重复张贴无关广告。');
    await tester.tap(find.text('关闭'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('block-author')));
    await tester.tap(find.byKey(const Key('block-author')));
    await tester.pumpAndSettle();
    expect(calls.any((call) => call.contains('/like')), isTrue);
    expect(calls, contains('POST /api/v1/reports'));
    expect(
      calls.any((call) => call.startsWith('PUT /api/v1/me/blocks/')),
      isTrue,
    );

    Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
    await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byKey(const Key('open-floor')))).pop();
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('login-email')), findsOneWidget);
    final accountScroll = find.descendant(
      of: find.byType(AccountTab),
      matching: find.byWidgetPredicate(
        (widget) =>
            widget is Scrollable && widget.axisDirection == AxisDirection.down,
      ),
    );
    await tester.scrollUntilVisible(
      find.byKey(const Key('load-reputation')),
      400,
      scrollable: accountScroll,
    );
    await tester.tap(find.byKey(const Key('load-reputation')));
    await tester.pumpAndSettle();
    expect(calls, contains('GET /api/v1/me/reputation'));
    await tester.scrollUntilVisible(
      find.byKey(const Key('reputation-dec-widget')),
      200,
      scrollable: accountScroll,
    );
    await tester.tap(find.byKey(const Key('reputation-dec-widget')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('appeal-reason')), '这是独立申诉。');
    await tester.scrollUntilVisible(
      find.byKey(const Key('submit-appeal')),
      200,
      scrollable: accountScroll,
    );
    await tester.tap(find.byKey(const Key('submit-appeal')));
    await tester.pumpAndSettle();
    expect(calls, contains('POST /api/v1/me/appeals'));
    await tester.scrollUntilVisible(
      find.byKey(const Key('block-handle')),
      400,
      scrollable: accountScroll,
    );
    await tester.enterText(find.byKey(const Key('block-handle')), 'qiao-bei');
    await tester.scrollUntilVisible(
      find.byKey(const Key('block-user')),
      200,
      scrollable: accountScroll,
    );
    await tester.tap(find.byKey(const Key('block-user')));
    await tester.pumpAndSettle();
    expect(calls, contains('PUT /api/v1/me/blocks/qiao-bei'));
    await tester.scrollUntilVisible(
      find.textContaining('不是只退出这一台设备'),
      400,
      scrollable: accountScroll,
    );
    expect(find.textContaining('不是只解除微信绑定'), findsOneWidget);
    await tester.enterText(
      find.byKey(const Key('closure-confirmation')),
      '注销社区账号',
    );
    await tester.scrollUntilVisible(
      find.byKey(const Key('close-account')),
      200,
      scrollable: accountScroll,
    );
    await tester.drag(accountScroll, const Offset(0, -220));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('close-account')));
    await tester.pumpAndSettle();
    expect(calls, contains('POST /api/v1/account/closure'));
    expect(api.token, isNull);
  });

  testWidgets(
    'proof submit retries one intent and starts a new intent after editing',
    (WidgetTester tester) async {
      final requests = <Map<String, dynamic>>[];
      final firstResponse = Completer<Map<String, dynamic>>();
      final api =
          CommunityApi(
              origin: 'http://127.0.0.1',
              send: (method, path, json, token) async {
                if (path == '/api/v1/home') {
                  return {
                    'news': bundle.news,
                    'topTopics': bundle.topTopics,
                    'topicsState': 'ok',
                  };
                }
                if (path == '/api/v1/discussions' && method == 'POST') {
                  requests.add(Map<String, dynamic>.from(json!));
                  if (requests.length == 1) {
                    return firstResponse.future;
                  }
                  return {'topicId': 116 + requests.length, 'state': 'pending'};
                }
                if (path.startsWith('/api/v1/me/submissions/topic/')) {
                  return {'found': false};
                }
                return {};
              },
            )
            ..token = 'session-token'
            ..user = {'forumUserId': 17, 'handle': 'lin-an'};

      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      await tester.tap(find.text('我的'));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const Key('proof-title')));
      await tester.enterText(find.byKey(const Key('proof-title')), '第一份证明');
      await tester.ensureVisible(find.byKey(const Key('proof-body')));
      await tester.enterText(find.byKey(const Key('proof-body')), '证明正文一');
      await tester.ensureVisible(find.byKey(const Key('publish-proof')));
      final accountScroll = find.descendant(
        of: find.byType(AccountTab),
        matching: find.byWidgetPredicate(
          (widget) =>
              widget is Scrollable &&
              widget.axisDirection == AxisDirection.down,
        ),
      );
      await tester.tap(find.byKey(const Key('publish-proof')));
      await tester.pump();
      await tester.drag(accountScroll, const Offset(0, 600));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const Key('proof-title')));
      expect(
        tester
                .widget<TextField>(find.byKey(const Key('proof-title')))
                .enabled ??
            true,
        isFalse,
      );
      await tester.scrollUntilVisible(find.byKey(const Key('publish-proof')), 200, scrollable: accountScroll);
      expect(
        tester.widget<ListTile>(find.byKey(const Key('publish-proof'))).onTap,
        isNull,
      );
      firstResponse.completeError(ApiException(503, '临时失败，请重试。'));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.byKey(const Key('publish-proof')),
        200,
        scrollable: accountScroll,
      );
      await tester.tap(find.byKey(const Key('publish-proof')));
      await tester.pumpAndSettle();

      expect(requests, hasLength(2));
      expect(requests[1]['intentId'], requests[0]['intentId']);
      await tester.drag(accountScroll, const Offset(0, 1200));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(find.byKey(const Key('publish-proof')), 40, scrollable: accountScroll);
      expect(
        tester.widget<ListTile>(find.byKey(const Key('publish-proof'))).onTap,
        isNull,
      );

      tester.testTextInput.hide();
      await tester.pumpAndSettle();
      await tester.drag(accountScroll, const Offset(0, 600));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const Key('proof-title')));
      await tester.enterText(find.byKey(const Key('proof-title')), '第二份证明');
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const Key('publish-proof')));
      await tester.tap(find.byKey(const Key('publish-proof')));
      await tester.pumpAndSettle();

      expect(requests, hasLength(3));
      expect(requests[2]['intentId'], isNot(requests[0]['intentId']));
      expect(requests[2]['title'], '第二份证明');
    },
  );
}
