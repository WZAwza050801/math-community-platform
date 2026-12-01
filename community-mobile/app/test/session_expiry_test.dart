import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  test('expired authenticated request clears its current account', () async {
    final api = CommunityApi(origin: 'http://localhost', send: (_, _, _, _) async {
      throw ApiException(401, '登录已失效');
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    await expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    expect(api.token, isNull);
    expect(api.user, isNull);
  });

  test('simultaneous 401 responses invalidate the same session once', () async {
    final pending = <Completer<Map<String, dynamic>>>[];
    final api = CommunityApi(origin: 'http://localhost', send: (_, _, _, _) {
      final result = Completer<Map<String, dynamic>>();
      pending.add(result);
      return result.future;
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    var invalidations = 0;
    api.sessionInvalidations.addListener(() => invalidations++);
    final first = expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    final second = expectLater(api.getMine('/api/v1/me/notifications'), throwsA(isA<ApiException>()));
    pending[0].completeError(ApiException(401, '登录已失效'));
    pending[1].completeError(ApiException(401, '登录已失效'));
    await Future.wait([first, second]);
    expect(invalidations, 1);
    expect(api.token, isNull);
  });

  test('old account 401 cannot clear a newer account', () async {
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://localhost', send: (_, path, _, _) async {
      if (path == '/api/v1/auth/login') return {'token': 'token-b', 'user': {'forumUserId': 'b'}};
      return pending.future;
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    final oldRequest = api.getMine('/api/v1/me');
    final observed = expectLater(oldRequest, throwsA(isA<ApiException>()));
    await api.login('b', 'password');
    pending.completeError(ApiException(401, '旧会话失效'));
    await observed;
    expect(api.token, 'token-b');
    expect(api.user!['forumUserId'], 'b');
  });

  test('a delayed 401 cannot invalidate a newly issued session with the same token', () async {
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://localhost', send: (_, path, _, _) async {
      if (path == '/api/v1/auth/login') return {'token': 'same-token', 'user': {'forumUserId': 'a'}};
      return pending.future;
    })..token = 'same-token'..user = {'forumUserId': 'a'};
    final observed = expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    await api.login('a', 'password');
    pending.completeError(ApiException(401, '旧会话失效'));
    await observed;
    expect(api.token, 'same-token');
    expect(api.user!['forumUserId'], 'a');
  });

  test('wrong login and closure passwords do not expire a valid session', () async {
    final api = CommunityApi(origin: 'http://localhost', send: (_, _, _, _) async {
      throw ApiException(401, '密码错误');
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    await expectLater(api.login('another', 'wrong'), throwsA(isA<ApiException>()));
    expect(api.token, 'token-a');
    await expectLater(api.closeAccount(email: 'a', password: 'wrong', confirmation: '确认', intentId: 'close-a'),
        throwsA(isA<ApiException>()));
    expect(api.token, 'token-a');
    expect(api.user!['forumUserId'], 'a');
  });

  testWidgets('expired session hides private account data and restores draft after same account login', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var expired = false;
    final api = CommunityApi(origin: 'http://localhost', send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login') {
        expired = false;
        return {'token': 'new-token-a', 'user': {'forumUserId': 'a', 'handle': 'alice'}};
      }
      if (expired) throw ApiException(401, '登录已失效');
      if (path == '/api/v1/me/notifications') return {'items': [{'id': 'n1', 'body': '私人通知'}]};
      if (path == '/api/v1/me/posts') return {'topics': [{'topicId': 1, 'title': '私人主题'}], 'replies': []};
      return {};
    })..token = 'token-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.loadNotifications();
    await state.loadMyPosts();
    state.title.value.text = '尚未发表的证明';
    state.body.value.text = '合成草稿';
    state.revisionTopicId.value = 102;
    state.revisionExpectedVersion.value = 2;
    state.revisionBody.value.text = '尚未提交的修订';
    await tester.pump();
    expect(state.notifications, isNotEmpty);
    expect(state.myTopics, isNotEmpty);
    expired = true;
    await state.loadNotifications();
    await tester.pump();
    expect(api.token, isNull);
    expect(state.notifications, isEmpty);
    expect(state.myTopics, isEmpty);
    expect(find.text('私人主题'), findsNothing);
    await state.login();
    await tester.pumpAndSettle();
    expect(api.user!['forumUserId'], 'a');
    expect(state.title.value.text, '尚未发表的证明');
    expect(state.body.value.text, '合成草稿');
    expect(state.revisionTopicId.value, 102);
    expect(state.revisionBody.value.text, '尚未提交的修订');
  });

  testWidgets('expired session hides the open reply and restores it for the same account', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://localhost', send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      if (path == '/api/v1/me/discussions/102/likes') return {'topicId': 102, 'likedPostNumbers': <int>[]};
      if (path == '/api/v1/auth/login') return {'token': 'new-token-a', 'user': {'forumUserId': 'a'}};
      throw ApiException(401, '登录已失效');
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '未发表的引用回复');
    await expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('quote-body')), findsNothing);
    await api.login('a', 'password');
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    await state.reload();
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).controller!.text, '未发表的引用回复');
  });
}
