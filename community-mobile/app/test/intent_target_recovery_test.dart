import 'dart:io';

import 'package:community_app/catalog.dart';
import 'package:community_app/account_draft_store.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'reply_navigation_test.dart' as helpers;
import 'account_draft_navigation_test.dart' as account_helpers;

Future<void> waitUntil(WidgetTester tester, bool Function() ready) async {
  for (var i = 0; i < 300; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump();
    if (ready()) return;
  }
  fail('等待回复请求结束超时');
}

void main() {
  for (final recovering in [true, false]) {
    for (final sameTopic in [false, true]) {
      testWidgets('revision ${recovering ? 'lookup' : 'post'} ${sameTopic ? 'matching' : 'mismatched'} receipt', (tester) async {
        final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
        final dir = Directory.systemTemp.createTempSync('account-draft-test-');
        addTearDown(() => account_helpers.cleanupTemp(dir));
        var writes = 0;
        var queries = 0;
        final api = CommunityApi(origin: 'http://test.example',
          accountDraftStore: AccountDraftStore(ReplyDraftStore(directory: () async => dir)),
          send: (method, path, json, token) async {
            if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
            if (path == '/api/v1/me/posts') {
              return {'topics': [
              {'topicId': 221, 'title': '退回的证明', 'state': 'needs_revision',
               'version': 2, 'reviewReason': '请补充假设', 'sourceMarkdown': '原稿'}], 'replies': <Object>[]};
            }
            if (path == '/api/v1/discussions/221/revisions') {
              writes++;
              if (recovering && writes == 1) throw ApiException(503, '结果未知');
              return {'topicId': sameTopic ? 221 : 222, 'state': 'pending', 'version': 3};
            }
            if (path.startsWith('/api/v1/me/submissions/revision/')) {
              queries++;
              return {'found': true, 'topicId': sameTopic ? 221 : 222, 'state': 'pending', 'version': 3};
            }
            return {};
          })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
        await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
        await tester.pumpAndSettle();
        await tester.tap(find.text('我的'));
        await tester.pumpAndSettle();
        await account_helpers.waitAccountDisk(tester);
        final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
          (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
        await tester.scrollUntilVisible(find.byKey(const Key('load-my-posts')), 200, scrollable: scroll);
        await account_helpers.tapCentered(tester, const Key('load-my-posts'));
        await tester.pumpAndSettle();
        await tester.scrollUntilVisible(find.byKey(const Key('revise-topic-221')), 200, scrollable: scroll);
        await account_helpers.tapCentered(tester, const Key('revise-topic-221'));
        await tester.pumpAndSettle();
        await tester.scrollUntilVisible(find.byKey(const Key('revision-body')), 200, scrollable: scroll);
        await tester.enterText(find.byKey(const Key('revision-body')), '待确认修订');
        await account_helpers.waitAccountDisk(tester);
        await tester.scrollUntilVisible(find.byKey(const Key('submit-revision')), 200, scrollable: scroll);
        await account_helpers.tapCentered(tester, const Key('submit-revision'));
        await waitUntil(tester, () => writes == 1 && !(tester.state(find.byType(AccountTab)) as dynamic).publishingRevision);
        await account_helpers.waitAccountDisk(tester);
        if (recovering) {
          await account_helpers.tapCentered(tester, const Key('submit-revision'));
          await waitUntil(tester, () => queries == 1 && !(tester.state(find.byType(AccountTab)) as dynamic).publishingRevision);
          await account_helpers.waitAccountDisk(tester);
        }
        final state = tester.state(find.byType(AccountTab)) as dynamic;
        expect(writes, 1);
        expect(queries, recovering ? 1 : 0);
        expect(state.revisionWasSubmitted.value, sameTopic);
        expect(state.revisionResultPending.value, !sameTopic);
        if (!sameTopic) expect(state.revisionBody.value.text, '待确认修订');
      });
    }
  }
  for (final recovering in [true, false]) {
    for (final sameTopic in [false, true]) {
      testWidgets('reply ${recovering ? 'lookup' : 'post'} ${sameTopic ? 'matching' : 'mismatched'} receipt', (tester) async {
        final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
        final dir = Directory.systemTemp.createTempSync('reply-navigation-');
        addTearDown(() => helpers.removeTempDirectory(dir));
        var writes = 0;
        var queries = 0;
        final api = CommunityApi(origin: 'http://reply-a.example',
          replyDraftStore: ReplyDraftStore(directory: () async => dir),
          send: (method, path, json, token) async {
            if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
            if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
            if (path == '/api/v1/discussions/102/replies') {
              writes++;
              if (recovering && writes == 1) throw ApiException(503, '结果未知');
              return {'topicId': sameTopic ? 102 : 101, 'postNumber': 7, 'state': 'published'};
            }
            if (path.startsWith('/api/v1/me/submissions/reply/')) {
              queries++;
              return {'found': true, 'topicId': sameTopic ? 102 : 101, 'postNumber': 7, 'state': 'published'};
            }
            return {};
          })..token = 'session-a'..user = {'forumUserId': 'user-a'};
        await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
        await tester.pumpAndSettle();
        openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
        await tester.pumpAndSettle();
        await helpers.waitForStorage(tester);
        await tester.tap(find.byKey(const Key('quote-floor')));
        await tester.pumpAndSettle();
        await tester.enterText(find.byKey(const Key('quote-body')), '待确认的引用回复');
        final scroll = find.descendant(of: find.byType(DiscussionPage), matching: find.byWidgetPredicate(
          (widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
        await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: scroll);
        await tester.tap(find.byKey(const Key('submit-quote')));
        await waitUntil(tester, () => writes == 1 && !(tester.state(find.byType(DiscussionPage)) as dynamic).submittingReply);
        await helpers.flushStorage(tester);
        if (recovering) {
          await tester.tap(find.byKey(const Key('submit-quote')));
          await waitUntil(tester, () => queries == 1 && !(tester.state(find.byType(DiscussionPage)) as dynamic).submittingReply);
          await helpers.flushStorage(tester);
        }
        expect(writes, 1);
        expect(queries, recovering ? 1 : 0);
        final state = tester.state(find.byType(DiscussionPage)) as dynamic;
        expect(state.replySubmitted.value, sameTopic);
        expect(state.replyPending.value, !sameTopic);
        if (!sameTopic) expect(state.replyBody.value.text, '待确认的引用回复');
      });
    }
  }
}
