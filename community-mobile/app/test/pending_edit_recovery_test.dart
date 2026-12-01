import 'dart:io';

import 'package:community_app/account_draft_store.dart';
import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'account_draft_navigation_test.dart' as account;
import 'reply_navigation_test.dart' as reply;

class FailingReplyStore extends ReplyDraftStore {
  FailingReplyStore(Directory dir) : super(directory: () async => dir);
  bool failRecovery = false;

  @override
  Future<String> save(String origin, String owner, int topicId, int postNumber,
      Map<String, dynamic> data, {required Future<String?> expected}) {
    if (failRecovery && data['pending'] == false) {
      return Future.error(const FileSystemException('恢复草稿写入失败'));
    }
    return super.save(origin, owner, topicId, postNumber, data, expected: expected);
  }
}

Future<void> waitUntil(WidgetTester tester, bool Function() ready) async {
  for (var i = 0; i < 300; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump();
    if (ready()) return;
  }
  fail('等待请求或草稿存储完成超时');
}

void main() {
  for (final outcome in ['cancel', 'confirm', 'switch', 'storage']) {
    final confirm = outcome == 'confirm';
    testWidgets('pending reply $outcome editing without sending again', (tester) async {
      final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
      final dir = Directory.systemTemp.createTempSync('reply-navigation-');
      addTearDown(() => reply.removeTempDirectory(dir));
      final store = FailingReplyStore(dir);
      var writes = 0;
      final api = CommunityApi(
        origin: 'http://reply-a.example',
        replyDraftStore: store,
        send: (method, path, json, token) async {
          if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
          if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
          if (path == '/api/v1/discussions/102/replies') {
            writes++;
            throw ApiException(503, '结果未知');
          }
          return {};
        },
      )..token = 'session-a'..user = {'forumUserId': 'user-a'};
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await reply.waitForStorage(tester);
      await tester.tap(find.byKey(const Key('quote-floor')));
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const Key('quote-body')), '原有回复正文');
      final scroll = find.descendant(of: find.byType(DiscussionPage), matching: find.byWidgetPredicate(
        (widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
      await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: scroll);
      await tester.tap(find.byKey(const Key('submit-quote')));
      final state = tester.state(find.byType(DiscussionPage)) as dynamic;
      await waitUntil(tester, () => writes == 1 && !state.submittingReply);
      await reply.flushStorage(tester);
      final oldIntent = state.replyIntent.value;
      final excerpt = state.replyExcerpt.value;
      await tester.scrollUntilVisible(find.byKey(const Key('recover-reply-edit')), 150, scrollable: scroll);
      await tester.tap(find.byKey(const Key('recover-reply-edit')));
      await tester.pumpAndSettle();
      expect(find.textContaining('可能已'), findsWidgets);
      expect(find.textContaining('重复'), findsWidgets);
      if (outcome == 'switch') {
        api.token = 'session-b';
        api.user = {'forumUserId': 'user-b'};
      }
      if (outcome == 'storage') store.failRecovery = true;
      await tester.tap(find.text(outcome == 'cancel' ? '取消' : '继续编辑').last);
      await tester.pumpAndSettle();
      if (outcome != 'storage' && outcome != 'switch') await reply.flushStorage(tester);
      if (outcome == 'switch' || outcome == 'storage') {
        await waitUntil(tester, () => state.replyDiskWrites == 0);
        final saved = await tester.runAsync(() => api.replyDraftStore!.load(api.origin, 'user-a', 102, 3));
        expect(saved!.data!['pending'], true);
        expect(saved.data!['intent'], oldIntent);
        expect(saved.data!['body'], '原有回复正文');
        expect(writes, 1);
        return;
      }
      expect(writes, 1);
      expect(state.replyBody.value.text, '原有回复正文');
      expect(state.replyExcerpt.value, excerpt);
      expect(state.replyPending.value, !confirm);
      expect(state.replyIntent.value == oldIntent, !confirm);
    });

    testWidgets('pending revision $outcome editing without sending again', (tester) async {
      final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
      final dir = Directory.systemTemp.createTempSync('account-draft-test-');
      addTearDown(() => account.cleanupTemp(dir));
      final backing = FailingReplyStore(dir);
      var writes = 0;
      final api = CommunityApi(
        origin: 'http://test.example',
        accountDraftStore: AccountDraftStore(backing),
        send: (method, path, json, token) async {
          if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
          if (path == '/api/v1/me/posts') {
            return {'topics': [{'topicId': 221, 'title': '退回的证明', 'state': 'needs_revision',
              'version': 2, 'reviewReason': '请补充假设', 'sourceMarkdown': '原稿'}], 'replies': <Object>[]};
          }
          if (path == '/api/v1/discussions/221/revisions') {
            writes++;
            throw ApiException(503, '结果未知');
          }
          return {};
        },
      )..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      await tester.tap(find.text('我的'));
      await tester.pumpAndSettle();
      await account.waitAccountDisk(tester);
      final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
      await tester.scrollUntilVisible(find.byKey(const Key('load-my-posts')), 200, scrollable: scroll);
      await account.tapCentered(tester, const Key('load-my-posts'));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(find.byKey(const Key('revise-topic-221')), 200, scrollable: scroll);
      await account.tapCentered(tester, const Key('revise-topic-221'));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(find.byKey(const Key('revision-body')), 200, scrollable: scroll);
      await tester.enterText(find.byKey(const Key('revision-body')), '原有修订正文');
      await account.waitAccountDisk(tester);
      await tester.scrollUntilVisible(find.byKey(const Key('submit-revision')), 200, scrollable: scroll);
      await account.tapCentered(tester, const Key('submit-revision'));
      final state = tester.state(find.byType(AccountTab)) as dynamic;
      await waitUntil(tester, () => writes == 1 && !state.publishingRevision);
      await account.waitAccountDisk(tester);
      final oldIntent = state.revisionIntent.value;
      await tester.scrollUntilVisible(find.byKey(const Key('recover-revision-edit')), 200, scrollable: scroll);
      await account.tapCentered(tester, const Key('recover-revision-edit'));
      await tester.pumpAndSettle();
      expect(find.textContaining('可能已'), findsWidgets);
      expect(find.textContaining('重复'), findsWidgets);
      if (outcome == 'switch') {
        api.token = 'session-b';
        api.user = {'forumUserId': 'b', 'handle': 'bob'};
      }
      if (outcome == 'storage') backing.failRecovery = true;
      await tester.tap(find.text(outcome == 'cancel' ? '取消' : '继续编辑').last);
      await tester.pumpAndSettle();
      if (outcome == 'switch' || outcome == 'storage') {
        if (outcome == 'storage') await waitUntil(tester, () => state.accountRevisionDisk.writes == 0);
        final saved = await tester.runAsync(() => api.accountDraftStore!.load(api.origin, 'a', 'revision'));
        expect(saved!.data!['pending'], true);
        expect(saved.data!['intent'], oldIntent);
        expect(saved.data!['body'], '原有修订正文');
        expect(writes, 1);
        return;
      }
      await account.waitAccountDisk(tester);
      expect(writes, 1);
      expect(state.revisionBody.value.text, '原有修订正文');
      expect(state.revisionTopicId.value, 221);
      expect(state.revisionExpectedVersion.value, 2);
      expect(state.revisionResultPending.value, !confirm);
      expect(state.revisionIntent.value == oldIntent, !confirm);
    });
  }
}
