import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets('invalid login and logout receipts keep the current account and show an error', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login' || path == '/api/v1/auth/logout') return {};
      if (path == '/api/v1/me/notifications') return {'items': []};
      if (path == '/api/v1/me/posts') return {'topics': [], 'replies': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.login();
    await tester.pump();
    expect(api.token, 'session-a');
    expect(state.message, contains('登录结果无法确认'));
    await state.logout();
    await tester.pump();
    expect(api.token, 'session-a');
    expect(state.message, contains('退出结果尚未确认'));
  });

  testWidgets('login failure from previous service cannot overwrite current service', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final pending = Completer<Map<String, dynamic>>();
    final oldApi = CommunityApi(origin: 'http://one.example', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login') return pending.future;
      return {};
    });
    final newApi = CommunityApi(origin: 'http://two.example', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      return {};
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: oldApi));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    var state = tester.state(find.byType(AccountTab)) as dynamic;
    final login = state.login() as Future<void>;
    await tester.pump();
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: newApi));
    await tester.pumpAndSettle();
    state = tester.state(find.byType(AccountTab)) as dynamic;
    expect(state.message, '服务已变化，请登录后继续。');
    pending.completeError(ApiException(500, 'A 服务私人错误'));
    await login;
    await tester.pump();
    expect(state.message, '服务已变化，请登录后继续。');
  });

  testWidgets('login switch clears previous private inputs and lists before new loads finish', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final notificationsB = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login') return {'token': 'session-b', 'user': {'forumUserId': 'b', 'handle': 'bob'}};
      if (path == '/api/v1/me/notifications') return token == 'session-b' ? notificationsB.future : {'items': [{'id': 'a-notice', 'body': 'A 私人通知'}]};
      if (path == '/api/v1/me/posts') return {'topics': [{'title': 'A 私人帖子'}], 'replies': []};
      if (path == '/api/v1/me/reputation') return {'netPoints': 7, 'publicTrustLevel': '普通', 'entries': [{'reason': 'A 私人风评'}]};
      return {};
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    expect(state.proofOwner.value, isNull);
    api.token = 'session-a';
    api.user = {'forumUserId': 'a', 'handle': 'alice'};
    await state.loadNotifications();
    await state.loadMyPosts();
    await state.loadReputation();
    state.appealDecisionId.text = 'A decision';
    state.appealReason.text = 'A 私人申诉';
    state.blockHandle.text = 'A 屏蔽对象';
    state.email.text = 'b@example.test';
    final login = state.login() as Future<void>;
    await tester.pump();
    expect(api.token, 'session-b');
    expect(state.appealDecisionId.text, isEmpty);
    expect(state.appealReason.text, isEmpty);
    expect(state.blockHandle.text, isEmpty);
    expect(state.notifications, isEmpty);
    expect(state.myTopics, isEmpty);
    expect(state.reputationEntries, isEmpty);
    expect(state.netPoints, isNull);
    notificationsB.complete({'items': []});
    await login;
    await tester.pump();
  });

  testWidgets('late safety lists cannot reveal a previous account after login changes', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final feed = Completer<Map<String, dynamic>>();
    final blocks = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/feed') return feed.future;
      if (path == '/api/v1/me/blocks') return blocks.future;
      if (path == '/api/v1/auth/login') return {'token':'session-b','user':{'forumUserId':'b','handle':'bob'}};
      if (path == '/api/v1/me/posts') return {'topics': [], 'replies': []};
      if (path == '/api/v1/me/notifications') return {'items': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId':'a','handle':'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    final loading = state.loadSafety() as Future<void>;
    await tester.pump();
    await state.login(); await tester.pump();
    feed.complete({'items':[{'id':102,'title':'上一位用户的个人流'}]});
    blocks.complete({'items':[{'handle':'lin-an','nickname':'上一位用户的屏蔽'}]});
    await loading; await tester.pump();
    expect(state.safetyFeed, isEmpty); expect(state.blockedUsers, isEmpty);
    expect(find.text('上一位用户的个人流'), findsNothing);
    expect(find.textContaining('上一位用户的屏蔽'), findsNothing);
  });

  testWidgets('expired safety read clears private lists and ignores a late response', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final blocks = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/feed') throw ApiException(401, '登录已失效');
      if (path == '/api/v1/me/blocks') return blocks.future;
      return {};
    })..token = 'session-a'..user = {'forumUserId':'a','handle':'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    final loading = state.loadSafety() as Future<void>;
    await tester.pump();
    expect(api.token, isNull);
    blocks.complete({'items':[{'handle':'lin-an','nickname':'私人名单'}]});
    await loading; await tester.pump();
    expect(state.safetyFeed, isEmpty); expect(state.blockedUsers, isEmpty);
    expect(find.textContaining('私人名单'), findsNothing);
  });

  testWidgets('old report list cannot appear after account changes', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final reports = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/reports') return reports.future;
      if (path == '/api/v1/auth/login') return {'token':'session-b','user':{'forumUserId':'b','handle':'bob'}};
      if (path == '/api/v1/me/posts') return {'topics': [], 'replies': []};
      if (path == '/api/v1/me/notifications') return {'items': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId':'a','handle':'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.text('我的')); await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    final pending = state.loadReports() as Future<void>;
    await tester.pump(); await state.login(); await tester.pump();
    reports.complete({'items':[{'reportId':'rep-old','topicId':102,'postNumber':3,'status':'processing'}]});
    await pending; await tester.pump();
    expect(state.myReports, isEmpty); expect(find.textContaining('rep-old'), findsNothing);
  });

  testWidgets('same account login preserves entered appeal text', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/auth/login') return {'token': 'session-a-new', 'user': {'forumUserId': 'a', 'handle': 'alice'}};
      if (path == '/api/v1/me/notifications') return {'items': []};
      if (path == '/api/v1/me/posts') return {'topics': [], 'replies': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a', 'handle': 'alice'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '尚未提交的申诉';
    await state.login();
    await tester.pump();
    expect(state.appealDecisionId.text, 'decision-a');
    expect(state.appealReason.text, '尚未提交的申诉');
  });

  testWidgets('old account profile response cannot overwrite new account message', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (method == 'PUT' && path == '/api/v1/me') return pending.future;
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    final save = state.saveProfile() as Future<void>;
    api.token = 'session-b';
    api.user = {'forumUserId': 'b'};
    state.message = 'B 当前状态';
    pending.complete({'campusBadge': 'A 私人结果'});
    await save;
    await tester.pump();
    expect(state.message, 'B 当前状态');
  });

  testWidgets('late block failure after leaving page does not update disposed state', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path.startsWith('/api/v1/me/blocks/')) return pending.future;
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.blockHandle.text = 'synthetic';
    final block = state.blockHandleNow(true) as Future<void>;
    await tester.pumpWidget(const SizedBox());
    pending.completeError(ApiException(500, '屏蔽失败'));
    await block;
    expect(tester.takeException(), isNull);
  });

  testWidgets('old appeal completion does not refresh or change new account', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final pending = Completer<Map<String, dynamic>>();
    final reputationTokens = <String?>[];
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/appeals') return pending.future;
      if (path == '/api/v1/me/reputation') {
        reputationTokens.add(token);
        return {'netPoints': 0, 'publicTrustLevel': '普通', 'entries': []};
      }
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '合成原因';
    final appeal = state.submitAppeal() as Future<void>;
    api.token = 'session-b';
    api.user = {'forumUserId': 'b'};
    state.message = 'B 当前状态';
    pending.complete({'appealId': 'a-private'});
    await appeal;
    await tester.pump();
    expect(state.message, 'B 当前状态');
    expect(reputationTokens, isEmpty);
  });

  testWidgets('double tap on pending appeal sends one request', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final pending = Completer<Map<String, dynamic>>();
    var calls = 0;
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/appeals') { calls++; return pending.future; }
      if (path == '/api/v1/me/reputation') return {'netPoints': 0, 'publicTrustLevel': '普通', 'entries': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '合成原因';
    final first = state.submitAppeal() as Future<void>;
    final second = state.submitAppeal() as Future<void>;
    expect(calls, 1);
    pending.complete({'appealId': 'one'});
    await Future.wait([first, second]);
    await tester.pump();
  });

  testWidgets('duplicate appeal preserves reason and is not reported as newly submitted', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/appeals') return {'appealId': 'apl-1', 'state': 'open', 'duplicate': true};
      if (path == '/api/v1/me/reputation') return {'netPoints': 0, 'publicTrustLevel': '普通', 'entries': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '本次新增的合成理由';
    await state.submitAppeal();
    await tester.pump();
    expect(state.message, contains('已有申诉'));
    expect(state.message, contains('未另行提交'));
    expect(state.appealReason.text, '本次新增的合成理由');
    await tester.scrollUntilVisible(
      find.byKey(const Key('submit-appeal')), 500,
      scrollable: find.descendant(of: find.byType(AccountTab), matching: find.byType(Scrollable)).first,
    );
    await tester.scrollUntilVisible(
      find.byKey(const Key('appeal-feedback')), -150,
      scrollable: find.descendant(of: find.byType(AccountTab), matching: find.byType(Scrollable)).first,
    );
    await tester.pumpAndSettle();
    final feedback = find.byKey(const Key('appeal-feedback'));
    expect(feedback, findsOneWidget);
    expect(tester.getRect(feedback).overlaps(tester.getRect(find.byType(AccountTab))), isTrue);
    expect(find.descendant(of: feedback, matching: find.textContaining('未另行提交')), findsOneWidget);
    await tester.scrollUntilVisible(
      find.byKey(const Key('appeal-reason')), -150,
      scrollable: find.descendant(of: find.byType(AccountTab), matching: find.byType(Scrollable)).first,
    );
    await tester.enterText(find.byKey(const Key('appeal-reason')), '修改后的理由');
    await tester.pump();
    expect(state.appealMessage, isEmpty);
    expect(find.byKey(const Key('appeal-feedback')), findsNothing);
  });

  testWidgets('appeal refresh preserves receipt and distinguishes later edits', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/appeals') return pending.future;
      if (path == '/api/v1/me/reputation') return {'netPoints': 0, 'publicTrustLevel': '普通', 'entries': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '先前理由';
    final operation = state.submitAppeal() as Future<void>;
    state.appealReason.text = '后来修改的理由';
    pending.complete({'appealId': 'apl-1', 'state': 'open', 'duplicate': false});
    await operation;
    await tester.pump();
    expect(state.message, contains('当前修改未提交'));
    expect(state.appealReason.text, '后来修改的理由');
  });

  testWidgets('incomplete appeal receipt is not presented as confirmed', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/appeals') return {'appealId': 'apl-1'};
      if (path == '/api/v1/me/reputation') return {'netPoints': 0, 'publicTrustLevel': '普通', 'entries': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '尚需核对的理由';
    await state.submitAppeal();
    await tester.pump();
    expect(state.message, contains('未确认'));
    expect(state.appealMessage, contains('未确认'));
    expect(state.appealReason.text, '尚需核对的理由');
  });

  testWidgets('new appeal confirmation stays visible after reputation refresh', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/appeals') return {'appealId': 'apl-1', 'state': 'open', 'duplicate': false};
      if (path == '/api/v1/me/reputation') return {'netPoints': 0, 'publicTrustLevel': '普通', 'entries': []};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '合成理由';
    await state.submitAppeal();
    await tester.pump();
    expect(state.message, contains('申诉 apl-1 已交给另一位站务'));
    expect(state.appealReason.text, '合成理由');
  });

  testWidgets('lost appeal response is uncertain and keeps the reason', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/appeals') throw ApiException(0, '网络错误');
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    state.appealDecisionId.text = 'decision-a';
    state.appealReason.text = '网络中断时的理由';
    await state.submitAppeal();
    await tester.pump();
    expect(state.message, contains('未确认'));
    expect(state.appealReason.text, '网络中断时的理由');
  });

  testWidgets('old service notification cannot navigate or unlock newer request', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final firstPending = Completer<Map<String, dynamic>>();
    final secondPending = Completer<Map<String, dynamic>>();
    var secondCalls = 0;
    CommunityApi apiFor(String origin, Completer<Map<String, dynamic>> pending, {bool second = false}) =>
        CommunityApi(origin: origin, send: (method, path, json, token) async {
          if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
          if (path.endsWith('/read')) {
            if (second) secondCalls++;
            return pending.future;
          }
          if (path == '/api/v1/me/notifications') return {'items': []};
          return {};
        })..token = 'same-token'..user = {'forumUserId': 'same-user'};
    final oldApi = apiFor('http://one.example', firstPending);
    final newApi = apiFor('http://two.example', secondPending, second: true);
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: oldApi));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    var state = tester.state(find.byType(AccountTab)) as dynamic;
    state.notifications = <Map<String, dynamic>>[{'id': 'old', 'body': '旧通知', 'topicId': 102, 'postNumber': 3}];
    final oldOpen = state.openNotification({'id': 'old', 'topicId': 102, 'postNumber': 3}) as Future<void>;
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: newApi));
    await tester.pumpAndSettle();
    state = tester.state(find.byType(AccountTab)) as dynamic;
    state.notifications = <Map<String, dynamic>>[{'id': 'new', 'body': '新通知'}];
    final newOpen = state.openNotification({'id': 'new'}) as Future<void>;
    firstPending.complete({'read': true});
    await oldOpen;
    await tester.pump();
    expect(find.byType(DiscussionPage), findsNothing);
    expect(state.openingNotification, isTrue);
    final duplicate = state.openNotification({'id': 'new'}) as Future<void>;
    expect(secondCalls, 1);
    secondPending.complete({'id': 'new', 'read': true});
    await Future.wait([newOpen, duplicate]);
    await tester.pump();
    expect(state.openingNotification, isFalse);
  });

  for (final failed in [false, true]) {
    testWidgets('discussion block ${failed ? 'error' : 'success'} from old account is hidden', (tester) async {
      final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
      final pending = Completer<Map<String, dynamic>>();
      final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path.startsWith('/api/v1/me/blocks/')) return pending.future;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a'};
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byKey(const Key('block-author')));
      await tester.tap(find.byKey(const Key('block-author')));
      await tester.pump();
      api.token = 'session-b';
      api.user = {'forumUserId': 'b'};
      if (failed) {
        pending.completeError(ApiException(500, 'A 屏蔽失败'));
      } else {
        pending.complete({'handle': 'synthetic'});
      }
      await tester.pumpAndSettle();
      expect(find.textContaining('已屏蔽'), findsNothing);
      expect(find.text('A 屏蔽失败'), findsNothing);
    });
  }
}
