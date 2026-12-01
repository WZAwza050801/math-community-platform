import 'dart:async';
import 'dart:io';

import 'package:community_app/account_draft_store.dart';
import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class FailingPendingCorrectionStore extends AccountDraftStore {
  FailingPendingCorrectionStore(super.backing);
  @override
  Future<String> save(String origin, String owner, String kind, Map<String, dynamic> data,
      {required Future<String?> expected}) {
    if (kind == 'correction' && data['pending'] == true) return Future.error(const FileSystemException('injected failure'));
    return super.save(origin, owner, kind, data, expected: expected);
  }
}

Future<void> waitFor(WidgetTester tester, bool Function() check) async {
  for (var i = 0; i < 160; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
    await tester.pump();
    if (check()) return;
  }
  fail('等待更正页面或草稿存储超时');
}

void cleanup(Directory dir) {
  if (!dir.existsSync()) return;
  final target = Directory(dir.resolveSymbolicLinksSync());
  final temp = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
  if (target.parent.path != temp.path || !target.path.split(Platform.pathSeparator).last.startsWith('correction-draft-test-')) {
    throw StateError('unexpected test directory');
  }
  target.deleteSync(recursive: true);
}

void main() {
  late DemoBundle bundle;
  setUp(() => bundle = DemoBundle.loadFile('../contracts/v1/demo.json'));

  testWidgets('lost correction response recovers by receipt after restarting', (tester) async {
    final dir = Directory.systemTemp.createTempSync('correction-draft-test-');
    addTearDown(() => cleanup(dir));
    final posts = <Map<String, dynamic>>[];
    var statusChecks = 0;
    Future<Map<String, dynamic>> send(String method, String path, Map<String, dynamic>? json, String? token) async {
      if (path == '/api/v1/discussions/102?postNumber=3') {
        return {'topic': {'id': 102}, 'targetState': 'visible', 'targetPostNumber': 3,
          'posts': [{'topicId': 102, 'postNumber': 3, 'version': 1,
            'sourceMarkdown': '原文', 'author': {'handle': 'lin-an'}}]};
      }
      if (path == '/api/v1/capabilities') return {'postCorrection': true};
      if (path.startsWith('/api/v1/me/submissions/correction/')) {
        statusChecks++;
        return {'found': true, 'kind': 'correction', 'correctionId': 4,
          'topicId': 102, 'postNumber': 3, 'state': 'published', 'version': 2};
      }
      if (method == 'POST' && path.endsWith('/corrections')) {
        posts.add(Map.of(json!));
        throw ApiException(0, '响应丢失');
      }
      return {};
    }
    CommunityApi api() => CommunityApi(origin: 'http://test.example', send: send,
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)))
      ..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'lin-an', 'emailVerified': true};
    Widget page(CommunityApi api) => CommunityScope(bundle: bundle, api: api,
      child: MaterialApp(home: CorrectionPage(api: api, topicId: 102, postNumber: 3)));
    await tester.pumpWidget(page(api()));
    await waitFor(tester, () => find.byKey(const Key('correction-body')).evaluate().isNotEmpty);
    await tester.enterText(find.byKey(const Key('correction-body')), '更正正文');
    await tester.enterText(find.byKey(const Key('correction-reason')), '补充假设');
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).writes == 0);
    await tester.scrollUntilVisible(find.byKey(const Key('correction-submit')), 250,
      scrollable: find.descendant(of: find.byType(CorrectionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('correction-submit')));
    await tester.tap(find.byKey(const Key('correction-submit')));
    await waitFor(tester, () => posts.length == 1 && (tester.state(find.byType(CorrectionPage)) as dynamic).pending == true);
    final intent = posts.single['intentId'];
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(page(api()));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).pending == true);
    await tester.scrollUntilVisible(find.byKey(const Key('correction-submit')), 250,
      scrollable: find.descendant(of: find.byType(CorrectionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('correction-submit')));
    await tester.tap(find.byKey(const Key('correction-submit')));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).done == true);
    expect(posts.length, 1);
    expect(posts.single['intentId'], intent);
    expect(statusChecks, 1);
    expect(find.textContaining('已公开'), findsOneWidget);
  });

  testWidgets('old service and non-author floors cannot submit', (tester) async {
    final dir = Directory.systemTemp.createTempSync('correction-draft-test-');
    addTearDown(() => cleanup(dir));
    var author = 'someone-else';
    var writes = 0;
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/discussions/102?postNumber=3') { return {'topic': {'id': 102}, 'targetState': 'visible',
          'targetPostNumber': 3, 'posts': [{'topicId': 102, 'postNumber': 3, 'version': 1,
            'sourceMarkdown': '原文', 'author': {'handle': author}}]}; }
        if (path == '/api/v1/capabilities') return {'topicKind': true};
        if (method == 'POST') writes++;
        return {};
      })..token = 'a'..user = {'forumUserId': 'a', 'handle': 'lin-an', 'emailVerified': true};
    Widget page() => CommunityScope(bundle: bundle, api: api, child: MaterialApp(
      home: CorrectionPage(api: api, topicId: 102, postNumber: 3)));
    await tester.pumpWidget(page());
    await waitFor(tester, () => find.textContaining('不是本人楼层').evaluate().isNotEmpty);
    expect(find.byKey(const Key('correction-submit')), findsNothing);
    await tester.pumpWidget(const SizedBox());
    author = 'lin-an';
    await tester.pumpWidget(page());
    await waitFor(tester, () => find.byKey(const Key('correction-body')).evaluate().isNotEmpty);
    await tester.enterText(find.byKey(const Key('correction-body')), '更正正文');
    await tester.enterText(find.byKey(const Key('correction-reason')), '理由');
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).writes == 0);
    await tester.scrollUntilVisible(find.byKey(const Key('correction-submit')), 250,
      scrollable: find.descendant(of: find.byType(CorrectionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('correction-submit')));
    await tester.tap(find.byKey(const Key('correction-submit')));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).message.toString().contains('不能确认支持'));
    expect(writes, 0);
    final saved = await tester.runAsync(() => api.accountDraftStore!.load(api.origin, 'a', 'correction'));
    expect(saved!.data!['body'], '更正正文');
  });

  testWidgets('a stale account cannot show or clear the old pending draft', (tester) async {
    final dir = Directory.systemTemp.createTempSync('correction-draft-test-');
    addTearDown(() => cleanup(dir));
    final reply = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/discussions/102?postNumber=3') { return {'topic': {'id': 102}, 'targetState': 'visible',
          'targetPostNumber': 3, 'posts': [{'topicId': 102, 'postNumber': 3, 'version': 1,
            'sourceMarkdown': '原文', 'author': {'handle': 'lin-an'}}]}; }
        if (path == '/api/v1/capabilities') return {'postCorrection': true};
        if (method == 'POST') return reply.future;
        return {};
      })..token = 'a'..user = {'forumUserId': 'a', 'handle': 'lin-an', 'emailVerified': true};
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(
      home: CorrectionPage(api: api, topicId: 102, postNumber: 3))));
    await waitFor(tester, () => find.byKey(const Key('correction-body')).evaluate().isNotEmpty);
    await tester.enterText(find.byKey(const Key('correction-body')), '原账号私有正文');
    await tester.enterText(find.byKey(const Key('correction-reason')), '理由');
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).writes == 0);
    await tester.scrollUntilVisible(find.byKey(const Key('correction-submit')), 250,
      scrollable: find.descendant(of: find.byType(CorrectionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('correction-submit')));
    await tester.tap(find.byKey(const Key('correction-submit')));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).pending == true);
    api.token = 'b'; api.user = {'forumUserId': 'b', 'handle': 'other', 'emailVerified': true};
    api.sessionInvalidations.value++;
    reply.complete({'correctionId': 5, 'topicId': 102, 'postNumber': 3, 'state': 'published', 'version': 2});
    await tester.pumpAndSettle();
    expect(find.text('原账号私有正文'), findsNothing);
    final stored = await tester.runAsync(() => api.accountDraftStore!.load(api.origin, 'a', 'correction'));
    expect(stored!.data!['body'], '原账号私有正文');
    expect(stored.data!['pending'], isTrue);
    final other = await tester.runAsync(() => api.accountDraftStore!.load(api.origin, 'b', 'correction'));
    expect(other!.data, isNull);
  });

  testWidgets('failure saving the pending request prevents the write', (tester) async {
    final dir = Directory.systemTemp.createTempSync('correction-draft-test-');
    addTearDown(() => cleanup(dir));
    var posts = 0;
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: FailingPendingCorrectionStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/discussions/102?postNumber=3') { return {'topic': {'id': 102}, 'targetState': 'visible',
          'targetPostNumber': 3, 'posts': [{'topicId': 102, 'postNumber': 3, 'version': 1,
            'sourceMarkdown': '原文', 'author': {'handle': 'lin-an'}}]}; }
        if (path == '/api/v1/capabilities') return {'postCorrection': true};
        if (method == 'POST') posts++;
        return {};
      })..token = 'a'..user = {'forumUserId': 'a', 'handle': 'lin-an', 'emailVerified': true};
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(
      home: CorrectionPage(api: api, topicId: 102, postNumber: 3))));
    await waitFor(tester, () => find.byKey(const Key('correction-body')).evaluate().isNotEmpty);
    await tester.enterText(find.byKey(const Key('correction-body')), '尚未提交正文');
    await tester.enterText(find.byKey(const Key('correction-reason')), '理由');
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).writes == 0);
    await tester.scrollUntilVisible(find.byKey(const Key('correction-submit')), 250,
      scrollable: find.descendant(of: find.byType(CorrectionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('correction-submit')));
    await tester.tap(find.byKey(const Key('correction-submit')));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).message.toString().contains('本次未发送'));
    expect(posts, 0);
    expect((tester.state(find.byType(CorrectionPage)) as dynamic).body.text, '尚未提交正文');
  });

  testWidgets('a mismatched receipt keeps the original pending draft', (tester) async {
    final dir = Directory.systemTemp.createTempSync('correction-draft-test-');
    addTearDown(() => cleanup(dir));
    var posts = 0;
    final store = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    await tester.runAsync(() => store.save('http://test.example', 'a', 'correction', {
      'topicId': 102, 'postNumber': 3, 'version': 1, 'body': '待确认正文', 'reason': '理由',
      'intent': 'correction-pending-01', 'pending': true, 'submitted': false,
    }, expected: Future.value(null)));
    final api = CommunityApi(origin: 'http://test.example', accountDraftStore: store,
      send: (method, path, json, token) async {
        if (method == 'POST') posts++;
        return {'found': true, 'kind': 'correction', 'correctionId': 3,
          'topicId': 102, 'postNumber': 4, 'state': 'published', 'version': 2};
      })..token = 'a'..user = {'forumUserId': 'a', 'handle': 'lin-an', 'emailVerified': true};
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(home: CorrectionPage(api: api))));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).pending == true);
    await tester.scrollUntilVisible(find.byKey(const Key('correction-submit')), 250,
      scrollable: find.descendant(of: find.byType(CorrectionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('correction-submit')));
    await tester.tap(find.byKey(const Key('correction-submit')));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).message.toString().contains('回执无法核对'));
    expect(posts, 0);
    final saved = await tester.runAsync(() => store.load('http://test.example', 'a', 'correction'));
    expect(saved!.data!['pending'], isTrue);
    expect(saved.data!['body'], '待确认正文');
  });

  testWidgets('original-floor read failure can be retried without treating it as a corrupt draft', (tester) async {
    final dir = Directory.systemTemp.createTempSync('correction-draft-test-');
    addTearDown(() => cleanup(dir));
    var reads = 0;
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/discussions/102?postNumber=3') {
          if (++reads == 1) throw ApiException(0, '断网');
          return {'topic': {'id': 102}, 'targetState': 'visible', 'targetPostNumber': 3,
            'posts': [{'topicId': 102, 'postNumber': 3, 'version': 1,
              'sourceMarkdown': '原文', 'author': {'handle': 'lin-an'}}]};
        }
        return {};
      })..token = 'a'..user = {'forumUserId': 'a', 'handle': 'lin-an', 'emailVerified': true};
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(
      home: CorrectionPage(api: api, topicId: 102, postNumber: 3))));
    await waitFor(tester, () => find.byKey(const Key('retry-correction-floor')).evaluate().isNotEmpty);
    expect((tester.state(find.byType(CorrectionPage)) as dynamic).diskError, isNull);
    await tester.tap(find.byKey(const Key('retry-correction-floor')));
    await waitFor(tester, () => find.byKey(const Key('correction-body')).evaluate().isNotEmpty);
    expect((tester.state(find.byType(CorrectionPage)) as dynamic).body.text, '原文');
  });

  testWidgets('history shows the current review state and returned text', (tester) async {
    final dir = Directory.systemTemp.createTempSync('correction-draft-test-');
    addTearDown(() => cleanup(dir));
    final api = CommunityApi(origin: 'http://test.example',
      accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
      send: (method, path, json, token) async {
        if (path == '/api/v1/me/corrections') { return {'items': [
          {'correctionId': 8, 'topicId': 102, 'postNumber': 3, 'state': 'returned',
           'reason': '补充', 'reviewReason': '请说明假设', 'sourceMarkdown': '退回的正文'},
        ]}; }
        return {};
      })..token = 'a'..user = {'forumUserId': 'a', 'handle': 'lin-an', 'emailVerified': true};
    await tester.pumpWidget(CommunityScope(bundle: bundle, api: api, child: MaterialApp(home: CorrectionPage(api: api))));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).loading == false);
    await tester.tap(find.byKey(const Key('correction-history')));
    await waitFor(tester, () => (tester.state(find.byType(CorrectionPage)) as dynamic).history.isNotEmpty);
    await tester.pump();
    expect(find.textContaining('已退回'), findsOneWidget);
    expect(find.textContaining('请说明假设', findRichText: true), findsOneWidget);
    expect(find.textContaining('退回的正文', findRichText: true), findsOneWidget);
  });
}
