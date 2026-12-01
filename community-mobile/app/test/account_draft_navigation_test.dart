import 'dart:io';

import 'package:community_app/account_draft_store.dart';
import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class FailingPendingAccountStore extends AccountDraftStore {
  FailingPendingAccountStore(super.backing);

  @override
  Future<String> save(String origin, String owner, String kind, Map<String, dynamic> data,
      {required Future<String?> expected}) {
    if (data['pending'] == true) return Future.error(const FileSystemException('injected failure'));
    return super.save(origin, owner, kind, data, expected: expected);
  }
}

Future<void> waitUntil(WidgetTester tester, bool Function() check) async {
  for (var i = 0; i < 150; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await tester.pump();
    if (check()) return;
  }
  fail('等待界面或本机存储超时');
}

Future<void> waitAccountDisk(WidgetTester tester) async {
  await waitUntil(tester, () {
    if (find.byType(AccountTab).evaluate().isEmpty) return false;
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    final proof = state.accountProofDisk;
    final revision = state.accountRevisionDisk;
    return proof.key != null && revision.key != null && !proof.loading && !revision.loading &&
        proof.error == null && revision.error == null && proof.writes == 0 && revision.writes == 0;
  });
}

Future<void> tapCentered(WidgetTester tester, Key key) async {
  final finder = find.byKey(key);
  if (finder.evaluate().isEmpty) {
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(finder, 200, scrollable: scroll);
  }
  await Scrollable.ensureVisible(tester.element(finder), alignment: 0.3);
  await tester.pumpAndSettle();
  await tester.tap(finder);
}

void cleanupTemp(Directory dir) {
  if (!dir.existsSync()) return;
  final resolved = dir.resolveSymbolicLinksSync();
  final temp = Directory.systemTemp.resolveSymbolicLinksSync();
  if (Directory(resolved).parent.path != temp || !Directory(resolved).path.split(Platform.pathSeparator).last.startsWith('account-draft-test-')) {
    throw StateError('unexpected test directory');
  }
  Directory(resolved).deleteSync(recursive: true);
}

void main() {
  late DemoBundle bundle;
  setUp(() => bundle = DemoBundle.loadFile('../contracts/v1/demo.json'));

  testWidgets('typed topic is saved and retried with the original type after restart', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final writes = <Map<String, dynamic>>[];
    Future<Map<String, dynamic>> send(String method, String path, Map<String, dynamic>? json, String? token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/capabilities') return {'topicKind': true};
      if (path.startsWith('/api/v1/me/submissions/topic/')) return {'found': false};
      if (method == 'POST' && path == '/api/v1/discussions') {
        writes.add(Map.of(json!));
        if (writes.length == 1) throw ApiException(503, '响应丢失');
        return {'topicId': 117, 'state': 'pending', 'topicKind': 'new_question'};
      }
      return {};
    }
    CommunityApi api() => CommunityApi(origin: 'http://test.example', send: send,
        accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)))
      ..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api())); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    await tester.enterText(find.byKey(const Key('proof-title')), '分类问题');
    await tester.enterText(find.byKey(const Key('proof-body')), '合成正文');
    tester.widget<DropdownButton<String>>(find.byKey(const Key('proof-kind'))).onChanged!('new_question');
    await tester.pumpAndSettle(); await waitAccountDisk(tester);
    await tapCentered(tester, const Key('publish-proof')); await waitUntil(tester, () => writes.isNotEmpty);
    await waitAccountDisk(tester);
    expect(writes.single['topicKind'], 'new_question');
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api())); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    expect(tester.widget<DropdownButton<String>>(find.byKey(const Key('proof-kind'))).value, 'new_question');
    await tapCentered(tester, const Key('publish-proof')); await waitUntil(tester, () => writes.length == 2);
    await waitAccountDisk(tester);
    expect(writes[1], writes[0]);
  });

  testWidgets('older server cannot silently drop a selected topic kind', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    var posts = 0;
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/capabilities') throw ApiException(404, '旧服务');
        if (method == 'POST' && path == '/api/v1/discussions') posts++;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    await tester.enterText(find.byKey(const Key('proof-title')), '新问题');
    await tester.enterText(find.byKey(const Key('proof-body')), '合成正文');
    tester.widget<DropdownButton<String>>(find.byKey(const Key('proof-kind'))).onChanged!('new_question');
    await tester.pumpAndSettle(); await waitAccountDisk(tester);
    await tapCentered(tester, const Key('publish-proof'));
    await waitUntil(tester, () => ((tester.state(find.byType(AccountTab)) as dynamic).message as String).contains('无法确认支持主题类型'));
    await waitAccountDisk(tester);
    expect(posts, 0);
    expect((tester.state(find.byType(AccountTab)) as dynamic).proofResultPending.value, isFalse);
    expect((tester.state(find.byType(AccountTab)) as dynamic).proofTopicKind.value, 'new_question');
  });

  testWidgets('a receipt without the selected type keeps the draft pending', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    var posts = 0;
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/capabilities') return {'topicKind': true};
        if (method == 'POST' && path == '/api/v1/discussions') {
          posts++;
          return {'topicId': 117, 'state': 'pending'};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    await tester.enterText(find.byKey(const Key('proof-title')), '新问题');
    await tester.enterText(find.byKey(const Key('proof-body')), '合成正文');
    tester.widget<DropdownButton<String>>(find.byKey(const Key('proof-kind'))).onChanged!('new_question');
    await tester.pumpAndSettle(); await waitAccountDisk(tester);
    await tapCentered(tester, const Key('publish-proof'));
    await waitUntil(tester, () => ((tester.state(find.byType(AccountTab)) as dynamic).message as String).contains('回执未确认'));
    await waitAccountDisk(tester);
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    expect(posts, 1);
    expect(state.proofResultPending.value, isTrue);
    expect(state.proofWasSubmitted.value, isFalse);
    expect(state.proofTopicKind.value, 'new_question');
  });

  testWidgets('new topics do not silently link a demo problem', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final writes = <Map<String, dynamic>>[];
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (method == 'POST' && path == '/api/v1/discussions') {
          writes.add(Map.of(json!));
          return {'topicId': 117, 'state': 'pending'};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    await tester.enterText(find.byKey(const Key('proof-title')), '提出一个新问题');
    await tester.enterText(find.byKey(const Key('proof-body')), '问题的具体陈述');
    await waitAccountDisk(tester);
    await tapCentered(tester, const Key('publish-proof'));
    await waitUntil(tester, () => writes.isNotEmpty);
    expect(writes.single['problemUid'], isNull);
    await waitAccountDisk(tester);
  });

  testWidgets('legacy pending topic retains its original problem on retry', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final store = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    await tester.runAsync(() => store.save('http://test.example', 'a', 'proof', {
      'title': '旧稿', 'body': '旧正文', 'intent': 'old-intent', 'pending': true, 'submitted': false,
    }, expected: Future.value(null)));
    final writes = <Map<String, dynamic>>[];
    final api = CommunityApi(origin: 'http://test.example', accountDraftStore: store,
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path.startsWith('/api/v1/me/submissions/topic/')) return {'found': false};
        if (method == 'POST' && path == '/api/v1/discussions') {
          writes.add(Map.of(json!));
          return {'topicId': 118, 'state': 'pending'};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    expect(tester.widget<TextField>(find.byKey(const Key('proof-problem'))).controller!.text, 'Q-A');
    await tapCentered(tester, const Key('publish-proof'));
    await waitUntil(tester, () => writes.isNotEmpty);
    expect(writes.single['problemUid'], 'Q-A');
    expect(writes.single['intentId'], 'old-intent');
    await waitAccountDisk(tester);
  });

  testWidgets('my topics distinguish public and private and recheck visibility when opened', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final requests = <String>[];
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        requests.add(path);
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/me/posts') {
          return {'topics': [
            {'topicId': 201, 'title': '公开主题', 'state': 'published', 'publiclyListed': true, 'topicKind': 'proof_attempt'},
            {'topicId': 202, 'title': '不公开主题', 'state': 'published', 'publiclyListed': false},
            {'topicId': 203, 'title': '待审主题', 'state': 'pending', 'publiclyListed': false, 'topicKind': 'new_question'},
            {'topicId': 204, 'title': '旧接口主题', 'state': 'published'}], 'replies': <Object>[]};
        }
        if (path.startsWith('/api/v1/discussions/201')) {
          throw ApiException(404, '讨论已撤下或不可见');
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    await tapCentered(tester, const Key('load-my-posts')); await tester.pumpAndSettle();
    final visible = tester.widget<ListTile>(find.byKey(const Key('my-topic-201')));
    final hidden = tester.widget<ListTile>(find.byKey(const Key('my-topic-202')));
    final pending = tester.widget<ListTile>(find.byKey(const Key('my-topic-203')));
    final unknown = tester.widget<ListTile>(find.byKey(const Key('my-topic-204')));
    expect((visible.subtitle as Text).data, '证明尝试 · 已公开');
    expect((hidden.subtitle as Text).data, '未公开');
    expect((pending.subtitle as Text).data, '新问题 · 待审');
    expect((unknown.subtitle as Text).data, '公开状态待核对');
    expect(visible.onTap, isNotNull);
    expect(hidden.onTap, isNull); expect(pending.onTap, isNull); expect(unknown.onTap, isNull);
    await tapCentered(tester, const Key('my-topic-201')); await tester.pumpAndSettle();
    expect(requests, contains('/api/v1/discussions/201?postNumber=1'));
    expect(find.text('讨论已撤下或不可见'), findsOneWidget);
    expect(find.text('公开主题'), findsNothing);
  });

  testWidgets('personal feed and block list change together after unblocking', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    var blocked = true;
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/me/feed') return {'items': blocked ? <Object>[] : [{'id': 102, 'title': '恢复的主题'}]};
        if (path == '/api/v1/me/blocks') return {'items': blocked ? [{'handle': 'lin-an', 'nickname': '林安'}] : <Object>[]};
        if (method == 'DELETE' && path == '/api/v1/me/blocks/lin-an') {
          blocked = false;
          return {'handle': 'lin-an', 'blocked': false};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('refresh-safety')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('refresh-safety')); await tester.pumpAndSettle();
    expect(find.text('个人流暂无主题。'), findsOneWidget);
    expect(find.text('林安 · lin-an'), findsOneWidget);
    await tester.scrollUntilVisible(find.byKey(const Key('unblock-listed-lin-an')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('unblock-listed-lin-an')); await tester.pumpAndSettle();
    expect(blocked, isFalse);
    expect(find.text('恢复的主题'), findsOneWidget);
    expect(find.text('还没有屏蔽用户。'), findsOneWidget);
    expect(find.text('林安 · lin-an'), findsNothing);
  });

  testWidgets('my reports show generic status and recheck their original floor', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final paths = <String>[];
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        paths.add(path);
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/me/reports') {
          return {'items': [{'reportId':'rep-1234','topicId':102,'postNumber':3,'status':'processing','note':'多余隐私'},
            {'reportId':'rep-5678','topicId':103,'postNumber':2,'status':'processed'}]};
        }
        if (path.startsWith('/api/v1/discussions/102')) {
          throw ApiException(404, '原楼层已撤下或不可见');
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle(); await waitAccountDisk(tester);
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-my-reports')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('load-my-reports')); await tester.pumpAndSettle();
    final account = tester.state(find.byType(AccountTab)) as dynamic;
    expect(account.myReports.first.containsKey('note'), isFalse);
    expect(find.textContaining('处理中'), findsOneWidget);
    expect(find.textContaining('已处理'), findsOneWidget);
    await tapCentered(tester, const Key('my-report-rep-1234')); await tester.pumpAndSettle();
    expect(paths, contains('/api/v1/discussions/102?postNumber=3'));
    expect(find.text('原楼层已撤下或不可见'), findsOneWidget);
  });

  testWidgets('proof draft survives switching bottom tabs', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)), send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    await tester.ensureVisible(find.byKey(const Key('proof-title')));
    await tester.enterText(find.byKey(const Key('proof-title')), '跨栏目证明');
    await tester.enterText(find.byKey(const Key('proof-body')), '正文保留');
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    await tester.tap(find.text('新闻'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    expect(tester.widget<TextField>(find.byKey(const Key('proof-title'))).controller!.text, '跨栏目证明');
    expect(tester.widget<TextField>(find.byKey(const Key('proof-body'))).controller!.text, '正文保留');
  });

  testWidgets('pending revision survives switching bottom tabs and confirms prior submission', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final writes = <Map<String, dynamic>>[];
    final queries = <String>[];
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)), send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/posts') {
        return {'topics': [
          {'topicId': 221, 'title': '退回的证明', 'state': 'needs_revision',
           'version': 2, 'reviewReason': '请补充假设', 'sourceMarkdown': '原稿'}], 'replies': <Object>[]};
      }
      if (path.startsWith('/api/v1/discussions/221/revisions')) {
        writes.add(Map.of(json!));
        throw ApiException(503, '响应丢失');
      }
      if (path.startsWith('/api/v1/me/submissions/revision/')) {
        queries.add(path);
        return {'found': true, 'state': 'pending', 'topicId': 221};
      }
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-my-posts')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('load-my-posts'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('revise-topic-221')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('revise-topic-221'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('revision-body')), 200, scrollable: scroll);
    await tester.enterText(find.byKey(const Key('revision-body')), '修订后的正文');
    await waitAccountDisk(tester);
    await tester.scrollUntilVisible(find.byKey(const Key('submit-revision')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('submit-revision'));
    await waitUntil(tester, () => writes.isNotEmpty);
    await waitAccountDisk(tester);
    expect(writes, hasLength(1));
    expect(find.byKey(const Key('discard-revision')), findsNothing);
    final intent = writes.single['intentId'];
    await tester.tap(find.text('新闻'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    final newScroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('revision-body')), 200, scrollable: newScroll);
    expect(tester.widget<TextField>(find.byKey(const Key('revision-body'))).controller!.text, '修订后的正文');
    await tester.scrollUntilVisible(find.byKey(const Key('submit-revision')), 40, scrollable: newScroll);
    await tapCentered(tester, const Key('submit-revision'));
    await waitUntil(tester, () => queries.isNotEmpty);
    await waitAccountDisk(tester);
    expect(queries, ['/api/v1/me/submissions/revision/$intent']);
    expect(writes, hasLength(1));
  });

  testWidgets('pending proof survives destroying app and restoring the account', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final writes = <Map<String, dynamic>>[];
    final queries = <String>[];
    Future<Map<String, dynamic>> send(String method, String path, Map<String, dynamic>? json, String? token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions' && method == 'POST') {
        writes.add(Map.of(json!));
        throw ApiException(503, '响应丢失');
      }
      if (path.startsWith('/api/v1/me/submissions/topic/')) {
        queries.add(path);
        return {'found': true, 'topicId': 117, 'state': 'pending'};
      }
      return {};
    }
    CommunityApi apiFor(String owner) => CommunityApi(origin: 'http://test.example', send: send,
        accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)))
      ..token = 'session-$owner'..user = {'forumUserId': owner, 'handle': owner};
    var api = apiFor('a');
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    await tester.enterText(find.byKey(const Key('proof-title')), '重启证明');
    await tester.enterText(find.byKey(const Key('proof-body')), '重启正文');
    await tester.enterText(find.byKey(const Key('proof-problem')), 'Q-B');
    await waitAccountDisk(tester);
    await tapCentered(tester, const Key('publish-proof'));
    await waitUntil(tester, () => writes.length == 1);
    await waitAccountDisk(tester);
    final intent = writes.single['intentId'];
    expect(writes.single['problemUid'], 'Q-B');
    await tester.pumpWidget(const SizedBox());
    api = apiFor('b');
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    expect(tester.widget<TextField>(find.byKey(const Key('proof-title'))).controller!.text, isEmpty);
    await tester.pumpWidget(const SizedBox());
    api = apiFor('a');
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    expect(tester.widget<TextField>(find.byKey(const Key('proof-title'))).controller!.text, '重启证明');
    expect(tester.widget<TextField>(find.byKey(const Key('proof-body'))).controller!.text, '重启正文');
    expect(tester.widget<TextField>(find.byKey(const Key('proof-problem'))).controller!.text, 'Q-B');
    await tapCentered(tester, const Key('publish-proof'));
    await waitUntil(tester, () => queries.isNotEmpty);
    expect(queries, ['/api/v1/me/submissions/topic/$intent']);
    expect(writes, hasLength(1));
    await waitAccountDisk(tester);
  });

  testWidgets('failed pending proof storage prevents post', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    var writes = 0;
    final api = CommunityApi(origin: 'http://test.example',
        accountDraftStore: FailingPendingAccountStore(ReplyDraftStore(directory: () async => dir)),
        send: (method, path, json, token) async {
          if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
          if (path == '/api/v1/discussions' && method == 'POST') writes++;
          return {};
        })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    await tester.enterText(find.byKey(const Key('proof-title')), '故障证明');
    await tester.enterText(find.byKey(const Key('proof-body')), '故障正文');
    await waitAccountDisk(tester);
    await tapCentered(tester, const Key('publish-proof'));
    await waitUntil(tester, () {
      final state = tester.state(find.byType(AccountTab)) as dynamic;
      return state.accountProofDisk.error != null;
    });
    expect(writes, 0);
    await tester.tap(find.text('新闻'));
    await tester.pumpAndSettle();
    expect(find.text('草稿尚未保存'), findsOneWidget);
    await tester.tap(find.text('继续编辑'));
    await tester.pumpAndSettle();
    expect(find.byType(AccountTab), findsOneWidget);
  });

  testWidgets('closure clears proof revision and reply only for the closed account', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    const origin = 'http://closure.example';
    final backing = ReplyDraftStore(directory: () async => dir);
    final drafts = AccountDraftStore(backing);
    const proof = {'title': '私有证明', 'body': '内容', 'intent': 'proof-1', 'pending': true, 'submitted': false};
    const revision = {'body': '私有修订', 'topicId': 221, 'version': 2, 'intent': 'revision-1', 'pending': true, 'submitted': false};
    const reply = {'body': '私有回复', 'excerpt': '原文', 'intent': 'reply-1', 'pending': true, 'submitted': false};
    await tester.runAsync(() async {
      for (final owner in ['a', 'b']) {
        await drafts.save(origin, owner, 'proof', proof, expected: Future.value(null));
        await drafts.save(origin, owner, 'revision', revision, expected: Future.value(null));
        await backing.save(origin, owner, 102, 3, reply, expected: Future.value(null));
      }
    });
    var closures = 0;
    final api = CommunityApi(origin: origin, replyDraftStore: backing, accountDraftStore: drafts,
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/account/closure') { closures++; return {'closureId': 'closed-a'}; }
        return {'items': []};
      })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('closure-confirmation')), 350, scrollable: scroll);
    await tester.enterText(find.byKey(const Key('closure-confirmation')), '注销社区账号');
    await tester.scrollUntilVisible(find.byKey(const Key('close-account')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('close-account'));
    final accountState = tester.state(find.byType(AccountTab)) as dynamic;
    await waitUntil(tester, () => (accountState.message as String).contains('注销回执 closed-a'));
    expect(closures, 1);
    final records = await tester.runAsync(() async => [
      (await drafts.load(origin, 'a', 'proof')).data,
      (await drafts.load(origin, 'a', 'revision')).data,
      (await backing.load(origin, 'a', 102, 3)).data,
      (await drafts.load(origin, 'b', 'proof')).data,
      (await drafts.load(origin, 'b', 'revision')).data,
      (await backing.load(origin, 'b', 102, 3)).data,
    ]);
    expect(records, [null, null, null, proof, revision, reply]);
  });

  testWidgets('revision must be explicitly discarded before opening another draft', (tester) async {
    final dir = Directory.systemTemp.createTempSync('account-draft-test-');
    addTearDown(() => cleanupTemp(dir));
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/me/posts') {
          return {'topics': [
            {'topicId': 221, 'title': '退回稿 A', 'state': 'needs_revision', 'version': 2, 'sourceMarkdown': '原稿 A'},
            {'topicId': 222, 'title': '退回稿 B', 'state': 'needs_revision', 'version': 3, 'sourceMarkdown': '原稿 B'},
          ], 'replies': <Object>[]};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('load-my-posts')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('load-my-posts'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('revise-topic-221')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('revise-topic-221'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('revision-body')), 200, scrollable: scroll);
    await tester.enterText(find.byKey(const Key('revision-body')), '已修改的 A');
    await waitAccountDisk(tester);
    await tester.scrollUntilVisible(find.byKey(const Key('revise-topic-221')), -200, scrollable: scroll);
    await tapCentered(tester, const Key('revise-topic-221'));
    await tester.scrollUntilVisible(find.byKey(const Key('revise-topic-222')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('revise-topic-222'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    expect(state.revisionBody.value.text, '已修改的 A');
    expect(state.revisionTopicId.value, 221);
    await tester.scrollUntilVisible(find.byKey(const Key('discard-revision')), 200, scrollable: scroll);
    await tapCentered(tester, const Key('discard-revision'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('取消'));
    await tester.pumpAndSettle();
    expect(state.revisionBody.value.text, '已修改的 A');
    await tapCentered(tester, const Key('discard-revision'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认放弃'));
    await waitUntil(tester, () => state.revisionTopicId.value == -1);
    await waitAccountDisk(tester);
    final removed = await tester.runAsync(() => api.accountDraftStore!.load(api.origin, 'a', 'revision'));
    expect(removed!.data, isNull);
    await tester.scrollUntilVisible(find.byKey(const Key('revise-topic-222')), -200, scrollable: scroll);
    await tapCentered(tester, const Key('revise-topic-222'));
    await tester.pumpAndSettle();
    await waitAccountDisk(tester);
    expect(state.revisionBody.value.text, '原稿 B');
    expect(state.revisionTopicId.value, 222);
  });
}
