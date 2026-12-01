import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:community_app/account_draft_store.dart';
import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:community_app/report_store.dart';
import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class FailingReportStore extends ReportStore {
  @override
  Future<ReportClearResult> clearAccount(String origin, String owner) async => throw const FileSystemException('unavailable');
}

class FailingAccountDraftStore extends AccountDraftStore {
  FailingAccountDraftStore(super.backing);
  @override
  Future<void> clearAccount(String origin, String owner) async => throw const FileSystemException('unavailable');
}

void cleanTemp(Directory dir) {
  if (!dir.existsSync()) return;
  final path = Directory(dir.resolveSymbolicLinksSync());
  final root = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
  if (path.parent.path != root.path || !path.path.split(Platform.pathSeparator).last.startsWith('report-close-')) {
    throw StateError('测试目录不在指定临时目录');
  }
  path.deleteSync(recursive: true);
}

Future<void> waitUntil(WidgetTester tester, bool Function() predicate) async {
  for (var i = 0; i < 200; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump();
    if (predicate()) return;
  }
  fail('等待账号注销超时');
}

Future<void> closeFromUi(WidgetTester tester) async {
  await tester.tap(find.text('我的'));
  await tester.pumpAndSettle();
  final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
      (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
  await tester.scrollUntilVisible(find.byKey(const Key('closure-confirmation')), 350, scrollable: scroll);
  await tester.enterText(find.byKey(const Key('closure-confirmation')), '注销社区账号');
  await tester.scrollUntilVisible(find.byKey(const Key('close-account')), 200, scrollable: scroll);
  await tester.tap(find.byKey(const Key('close-account')), warnIfMissed: false);
  await tester.pump();
}

void main() {
  test('login started before closure confirmation cannot reopen that account locally', () async {
    final closure = Completer<Map<String, dynamic>>();
    final delayedLogin = Completer<Map<String, dynamic>>();
    var loginCount = 0;
    final api = CommunityApi(origin: 'https://one.example', send: (method, path, json, token) {
      if (path == '/api/v1/account/closure') return closure.future;
      if (path == '/api/v1/auth/login') {
        loginCount++;
        if (loginCount == 1) return delayedLogin.future;
        return Future.value({'token': 'verified-new', 'user': {'forumUserId': 'a'}});
      }
      return Future.value({});
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    final closing = api.closeAccount(email: 'a@example.test', password: 'synthetic',
        confirmation: '注销社区账号', intentId: 'close-test');
    final login = api.login('a@example.test', 'synthetic');
    closure.complete({'closureId': 'closed-a'});
    await closing;
    delayedLogin.complete({'token': 'old-verification', 'user': {'forumUserId': 'a'}});
    await login;
    expect(api.accountClosedLocally('a'), isTrue);
    expect(api.accountClosedLocally('b'), isFalse);
    await api.login('a@example.test', 'synthetic');
    expect(api.accountClosedLocally('a'), isFalse);
  });

  testWidgets('closure clears only the original account report records', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-close-');
    addTearDown(() => cleanTemp(dir));
    final store = ReportStore(directory: () async => dir);
    const body = {'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': '测试', 'intentId': 'one'};
    await tester.runAsync(() async {
      await store.save('https://one.example', 'a', 102, 3, body);
      await store.save('https://one.example', 'b', 102, 3, body);
      await store.save('https://two.example', 'a', 102, 3, body);
    });
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'https://one.example', reportStore: store,
      send: (method, path, json, token) async => path == '/api/v1/account/closure'
          ? {'closureId': 'a'} : path == '/api/v1/home'
          ? {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'} : {'items': []})
      ..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await closeFromUi(tester);
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await waitUntil(tester, () => (state.message as String).contains('注销回执'));
    final results = await tester.runAsync(() async => [
      await store.load('https://one.example', 'a', 102, 3),
      await store.load('https://one.example', 'b', 102, 3),
      await store.load('https://two.example', 'a', 102, 3),
    ]);
    expect(results, [null, body, body]);
  });

  testWidgets('report cleanup failure does not prevent draft cleanup', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-close-failure-');
    addTearDown(() => cleanTemp(dir));
    final backing = ReplyDraftStore(directory: () async => dir);
    final drafts = AccountDraftStore(backing);
    const proof = {'title': 'title', 'body': 'body', 'intent': 'p', 'pending': true, 'submitted': false};
    await tester.runAsync(() => drafts.save('https://one.example', 'a', 'proof', proof, expected: Future.value(null)));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'https://one.example', reportStore: FailingReportStore(), accountDraftStore: drafts,
      send: (method, path, json, token) async => path == '/api/v1/account/closure'
          ? {'closureId': 'a'} : path == '/api/v1/home'
          ? {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'} : {'items': []})
      ..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await closeFromUi(tester);
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await waitUntil(tester, () => (state.message as String).contains('注销回执'));
    expect(state.message, contains('举报'));
    expect((await tester.runAsync(() => drafts.load('https://one.example', 'a', 'proof')))!.data, isNull);
  });

  testWidgets('one draft cleanup failure does not prevent separate reply and report cleanup', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-close-separate-');
    addTearDown(() => cleanTemp(dir));
    final accountBacking = ReplyDraftStore(directory: () async => Directory('${dir.path}${Platform.pathSeparator}account'));
    final replyBacking = ReplyDraftStore(directory: () async => Directory('${dir.path}${Platform.pathSeparator}reply'));
    final reportStore = ReportStore(directory: () async => dir);
    final accountStore = FailingAccountDraftStore(accountBacking);
    const reply = {'body': 'test', 'excerpt': 'quote', 'intent': 'reply', 'pending': true, 'submitted': false};
    const report = {'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': 'test', 'intentId': 'report'};
    await tester.runAsync(() async {
      await replyBacking.save('https://one.example', 'a', 102, 3, reply, expected: Future.value(null));
      await reportStore.save('https://one.example', 'a', 102, 3, report);
    });
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'https://one.example', reportStore: reportStore,
      accountDraftStore: accountStore, replyDraftStore: replyBacking,
      send: (method, path, json, token) async => path == '/api/v1/account/closure'
          ? {'closureId': 'a'} : path == '/api/v1/home'
          ? {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'} : {'items': []})
      ..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await closeFromUi(tester);
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await waitUntil(tester, () => (state.message as String).contains('注销回执'));
    expect(state.message, contains('本机草稿未能全部清除'));
    final records = await tester.runAsync(() async => [
      (await replyBacking.load('https://one.example', 'a', 102, 3)).data,
      await reportStore.load('https://one.example', 'a', 102, 3),
    ]);
    expect(records, [null, null]);
  });

  testWidgets('late closure keeps newer account active and clears original reports', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-close-race-');
    addTearDown(() => cleanTemp(dir));
    final store = ReportStore(directory: () async => dir);
    const body = {'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': '测试', 'intentId': 'one'};
    await tester.runAsync(() async {
      await store.save('https://one.example', 'a', 102, 3, body);
      await store.save('https://one.example', 'b', 102, 3, body);
    });
    final response = Completer<Map<String, dynamic>>();
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'https://one.example', reportStore: store,
      send: (method, path, json, token) => path == '/api/v1/account/closure'
          ? response.future : Future.value(path == '/api/v1/home'
          ? {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'} : {'items': []}))
      ..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await closeFromUi(tester);
    api.token = 'session-b';
    api.user = {'forumUserId': 'b'};
    response.complete({'closureId': 'a'});
    final key = sha256.convert(utf8.encode(jsonEncode(['https://one.example', 'a', 102, 3])));
    final file = File('${dir.path}${Platform.pathSeparator}pending-reports${Platform.pathSeparator}$key.json');
    await waitUntil(tester, () => !file.existsSync());
    for (var i = 0; i < 10; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
    }
    expect(api.token, 'session-b');
    final results = await tester.runAsync(() async => [
      await store.load('https://one.example', 'a', 102, 3),
      await store.load('https://one.example', 'b', 102, 3),
    ]);
    expect(results, [null, body]);
  });

  testWidgets('late closure blocks a newer session for the closed account from creating reports', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-close-same-account-');
    addTearDown(() => cleanTemp(dir));
    final store = ReportStore(directory: () async => dir);
    const body = {'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': '测试', 'intentId': 'one'};
    await tester.runAsync(() async {
      await store.save('https://one.example', 'a', 102, 3, body);
      await store.save('https://one.example', 'b', 102, 3, body);
      await store.save('https://two.example', 'a', 102, 3, body);
    });
    final response = Completer<Map<String, dynamic>>();
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var writes = 0;
    final api = CommunityApi(origin: 'https://one.example', reportStore: store,
      send: (method, path, json, token) {
        if (path == '/api/v1/account/closure') return response.future;
        if (path == '/api/v1/reports') writes++;
        if (path == '/api/v1/discussions/102?postNumber=3') return Future.value(bundle.discussion(102)!);
        return Future.value(path == '/api/v1/home'
            ? {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'} : {'items': []});
      })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await closeFromUi(tester);
    api.token = 'session-a-new';
    api.user = {'forumUserId': 'a'};
    response.complete({'closureId': 'a'});
    await waitUntil(tester, () => api.accountClosedLocally('a'));
    final key = sha256.convert(utf8.encode(jsonEncode(['https://one.example', 'a', 102, 3])));
    final file = File('${dir.path}${Platform.pathSeparator}pending-reports${Platform.pathSeparator}$key.json');
    await waitUntil(tester, () => !file.existsSync());
    for (var i = 0; i < 10; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
    }
    openDiscussion(tester.element(find.byType(AccountTab)), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    await waitUntil(tester, () => find.text('登录状态已变化，请使用原账号重新打开举报。').evaluate().isNotEmpty);
    expect(tester.widget<TextButton>(find.byKey(const Key('submit-report'))).onPressed, isNull);
    expect(writes, 0);
    final records = await tester.runAsync(() async => [
      await store.load('https://one.example', 'a', 102, 3),
      await store.load('https://one.example', 'b', 102, 3),
      await store.load('https://two.example', 'a', 102, 3),
    ]);
    expect(records, [null, body, body]);
  });

  for (final mode in ['missing', 'empty', 'server-error']) {
    testWidgets('unconfirmed closure $mode preserves session and report', (tester) async {
      final dir = Directory.systemTemp.createTempSync('report-close-unconfirmed-');
      addTearDown(() => cleanTemp(dir));
      final store = ReportStore(directory: () async => dir);
      const body = {'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': '测试', 'intentId': 'one'};
      await tester.runAsync(() => store.save('https://one.example', 'a', 102, 3, body));
      final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
      final api = CommunityApi(origin: 'https://one.example', reportStore: store,
        send: (method, path, json, token) async {
          if (path == '/api/v1/account/closure') {
            if (mode == 'server-error') throw ApiException(503, '暂时无法确认注销');
            return mode == 'missing' ? {} : {'closureId': ''};
          }
          if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
          return {'items': []};
        })..token = 'session-a'..user = {'forumUserId': 'a'};
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      await closeFromUi(tester);
      final state = tester.state(find.byType(AccountTab)) as dynamic;
      await waitUntil(tester, () => (state.message as String).contains('确认'));
      expect(api.token, 'session-a');
      expect(await tester.runAsync(() => store.load('https://one.example', 'a', 102, 3)), body);
    });
  }
}
