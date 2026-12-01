import 'dart:io';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/report_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class RejectRecoveryStore extends ReportStore {
  RejectRecoveryStore({required super.directory});
  bool failRestore = false;
  @override
  Future<String> saveUnsent(String origin, String owner, int topicId, int postNumber,
      {required String? rule, required String note, required String intentId, required Future<String?> expected}) {
    if (failRestore) return Future.error(StateError('恢复草稿失败'));
    return super.saveUnsent(origin, owner, topicId, postNumber,
        rule: rule, note: note, intentId: intentId, expected: expected);
  }
}

void removeTestDir(Directory dir) {
  if (!dir.existsSync()) return;
  final resolved = Directory(dir.resolveSymbolicLinksSync());
  final root = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
  if (resolved.parent.path != root.path || !resolved.path.split(Platform.pathSeparator).last.startsWith('report-draft-nav-')) {
    throw StateError('测试目录不在预期临时目录');
  }
  resolved.deleteSync(recursive: true);
}

Future<void> waitForInput(WidgetTester tester) async {
  for (var i = 0; i < 200; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump();
    final field = find.byKey(const Key('report-note'));
    if (field.evaluate().isNotEmpty && tester.widget<TextField>(field).enabled == true) return;
  }
  fail('等待举报表单读取超时');
}

Future<void> closeDialog(WidgetTester tester) async {
  final button = find.widgetWithText(TextButton, '关闭');
  for (var i = 0; i < 200; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump();
    if (button.evaluate().isNotEmpty && tester.widget<TextButton>(button).onPressed != null) {
      await tester.tap(button);
      await tester.pumpAndSettle();
      return;
    }
  }
  fail('等待举报草稿保存超时');
}

void main() {
  testWidgets('unfinished report returns only for its account and floor without posting', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-draft-nav-');
    addTearDown(() => removeTestDir(dir));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var posts = 0;
    final api = CommunityApi(origin: 'http://report.example', reportStore: ReportStore(directory: () async => dir),
      send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path.startsWith('/api/v1/discussions/102?postNumber=')) return bundle.discussion(102)!;
        if (path == '/api/v1/reports') posts++;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    Future<void> openReport() async {
      await tester.ensureVisible(find.byKey(const Key('report-floor')));
      await tester.tap(find.byKey(const Key('report-floor')));
      await tester.pumpAndSettle();
      await waitForInput(tester);
    }
    Future<void> closeReport() async {
      await closeDialog(tester);
    }
    await openReport();
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '未提交的合成举报说明');
    await closeReport();
    await openReport();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '未提交的合成举报说明');
    expect(tester.widget<DropdownButton<String>>(find.byKey(const Key('report-rule'))).value, 'spam');
    expect(posts, 0);
    await closeReport();
    api.token = 'session-b';
    api.user = {'forumUserId': 'user-b'};
    await openReport();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, isEmpty);
    expect(tester.widget<DropdownButton<String>>(find.byKey(const Key('report-rule'))).value, isNull);
    expect(posts, 0);
    await closeReport();
    api.token = 'session-a';
    api.user = {'forumUserId': 'user-a'};
    await openReport();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '未提交的合成举报说明');
    expect(posts, 0);
    await closeReport();
    openDiscussion(tester.element(find.byType(DiscussionPage)), bundle, 102, 4, api: api);
    await tester.pumpAndSettle();
    await openReport();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, isEmpty);
    await closeReport();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
    await tester.pumpAndSettle();
    await openReport();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '未提交的合成举报说明');
    expect(posts, 0);
    await closeReport();
  });

  testWidgets('unfinished report remains isolated across service origins and app rebuild', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-draft-nav-');
    addTearDown(() => removeTestDir(dir));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var posts = 0;
    CommunityApi makeApi(String origin) => CommunityApi(origin: origin, reportStore: ReportStore(directory: () async => dir),
      send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/reports') posts++;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    Future<void> mount(String origin) async {
      final api = makeApi(origin);
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const Key('report-floor')));
      await tester.tap(find.byKey(const Key('report-floor')));
      await tester.pumpAndSettle();
      await waitForInput(tester);
    }
    Future<void> unmount() async {
      await closeDialog(tester);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpAndSettle();
    }
    await mount('http://service-a.example');
    await tester.enterText(find.byKey(const Key('report-note')), '只属于第一服务的草稿');
    await unmount();
    await mount('http://service-b.example');
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, isEmpty);
    await unmount();
    await mount('http://service-a.example');
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '只属于第一服务的草稿');
    expect(posts, 0);
    await unmount();
  });

  testWidgets('session expiry locks an unfinished report and the original user can restore it', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-draft-nav-');
    addTearDown(() => removeTestDir(dir));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var posts = 0;
    final api = CommunityApi(origin: 'http://session.example', reportStore: ReportStore(directory: () async => dir),
      send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/auth/login') return {'token': 'new-session-a', 'user': {'forumUserId': 'user-a'}};
        if (path == '/api/v1/me') throw ApiException(401, '会话失效');
        if (path == '/api/v1/reports') posts++;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    Future<void> openReport() async {
      await tester.ensureVisible(find.byKey(const Key('report-floor')));
      await tester.tap(find.byKey(const Key('report-floor')));
      await tester.pumpAndSettle();
      await waitForInput(tester);
    }
    await openReport();
    await tester.enterText(find.byKey(const Key('report-note')), '会话失效前写下的草稿');
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 150)));
    await tester.pumpAndSettle();
    await expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    await tester.pumpAndSettle();
    expect(api.token, isNull);
    expect(tester.widget<TextButton>(find.byKey(const Key('submit-report'))).onPressed, isNull);
    expect(find.text('会话失效前写下的草稿'), findsNothing);
    await closeDialog(tester);
    await api.login('a', 'password');
    await openReport();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '会话失效前写下的草稿');
    expect(posts, 0);
    await closeDialog(tester);
  });

  testWidgets('accepted report with lost receipt recovers once and does not revive its old draft', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-draft-nav-');
    addTearDown(() => removeTestDir(dir));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var posts = 0;
    var lookups = 0;
    final api = CommunityApi(origin: 'http://pending.example', reportStore: ReportStore(directory: () async => dir),
      send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/reports') {
          posts++;
          throw ApiException(503, '服务端已受理但回执丢失');
        }
        if (path.startsWith('/api/v1/me/submissions/report/')) {
          lookups++;
          return {'found': true, 'reportId': 'rep-recovered'};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    Future<void> openReport({bool editable = true}) async {
      await tester.ensureVisible(find.byKey(const Key('report-floor')));
      await tester.tap(find.byKey(const Key('report-floor')));
      await tester.pumpAndSettle();
      if (editable) {
        await waitForInput(tester);
      } else {
        for (var i = 0; i < 200 && find.text('重试举报').evaluate().isEmpty; i++) {
          await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
          await tester.pump();
        }
        expect(find.text('重试举报'), findsOneWidget);
      }
    }
    Future<void> waitForText(String text) async {
      for (var i = 0; i < 200 && find.text(text).evaluate().isEmpty; i++) {
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
        await tester.pump();
      }
      expect(find.text(text), findsOneWidget);
    }
    await openReport();
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '提交后回执丢失的说明');
    for (var i = 0; i < 200; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
      if (tester.widget<TextButton>(find.byKey(const Key('submit-report'))).onPressed != null) break;
    }
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    await waitForText('重试举报');
    expect(posts, 1);
    await closeDialog(tester);
    await openReport(editable: false);
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '提交后回执丢失的说明');
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled, isFalse);
    await tester.tap(find.byKey(const Key('submit-report')));
    await tester.pumpAndSettle();
    await waitForText('已受理 rep-recovered。风评没有因此变化。');
    expect(posts, 1);
    expect(lookups, 1);
    await closeDialog(tester);
    await openReport();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, isEmpty);
    expect(posts, 1);
    await closeDialog(tester);
  });

  testWidgets('rejected report retains its pending record when restoring the draft fails', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-draft-nav-');
    addTearDown(() => removeTestDir(dir));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final store = RejectRecoveryStore(directory: () async => dir);
    final api = CommunityApi(origin: 'http://reject.example', reportStore: store,
      send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/reports') {
          store.failRestore = true;
          throw ApiException(422, '请修改说明');
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    await waitForInput(tester);
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '被拒绝的说明');
    await tester.tap(find.byKey(const Key('submit-report')));
    for (var i = 0; i < 200 && find.text('重试举报').evaluate().isEmpty; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
    }
    expect(find.text('重试举报'), findsOneWidget);
    final pending = await tester.runAsync(() => store.load('http://reject.example', 'user-a', 102, 3));
    expect(pending!['note'], '被拒绝的说明');
    await closeDialog(tester);
  });

  testWidgets('unsent report requires confirmation to discard and stays cleared on reopen', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-draft-nav-');
    addTearDown(() => removeTestDir(dir));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var posts = 0;
    final api = CommunityApi(origin: 'http://discard.example', reportStore: ReportStore(directory: () async => dir),
      send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/reports') posts++;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    Future<void> open() async {
      await tester.ensureVisible(find.byKey(const Key('report-floor')));
      await tester.tap(find.byKey(const Key('report-floor')));
      await tester.pumpAndSettle();
      await waitForInput(tester);
    }
    await open();
    await tester.enterText(find.byKey(const Key('report-note')), '需要主动清除的说明');
    for (var i = 0; i < 200; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
      final button = find.byKey(const Key('discard-unsent-report'));
      if (button.evaluate().isNotEmpty && tester.widget<TextButton>(button).onPressed != null) break;
    }
    await tester.tap(find.byKey(const Key('discard-unsent-report')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('继续编辑'));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '需要主动清除的说明');
    await tester.tap(find.byKey(const Key('discard-unsent-report')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认清除'));
    for (var i = 0; i < 200; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
      if (tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text.isEmpty) break;
    }
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, isEmpty);
    await closeDialog(tester);
    await open();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, isEmpty);
    expect(posts, 0);
    await closeDialog(tester);
  });

  testWidgets('discarding a pending report allows a new unsent draft to be saved', (tester) async {
    final dir = Directory.systemTemp.createTempSync('report-draft-nav-');
    addTearDown(() => removeTestDir(dir));
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://discard-pending.example', reportStore: ReportStore(directory: () async => dir),
      send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/reports') throw ApiException(503, '回执丢失');
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    Future<void> open() async {
      await tester.ensureVisible(find.byKey(const Key('report-floor')));
      await tester.tap(find.byKey(const Key('report-floor')));
      await tester.pumpAndSettle();
      await waitForInput(tester);
    }
    await open();
    await tester.tap(find.byKey(const Key('report-rule')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('垃圾信息').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '旧待确认举报');
    await tester.tap(find.byKey(const Key('submit-report')));
    for (var i = 0; i < 200 && find.byKey(const Key('discard-report')).evaluate().isEmpty; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
    }
    await tester.tap(find.byKey(const Key('discard-report')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('清除记录'));
    for (var i = 0; i < 200; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
      if (tester.widget<TextField>(find.byKey(const Key('report-note'))).enabled == true) break;
    }
    await tester.enterText(find.byKey(const Key('report-note')), '新的未提交草稿');
    await closeDialog(tester);
    expect(find.byKey(const Key('report-note')), findsNothing);
    await open();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '新的未提交草稿');
    await closeDialog(tester);
  });
}
