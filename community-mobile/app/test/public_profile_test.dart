import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  late DemoBundle bundle;
  setUp(() => bundle = DemoBundle.loadFile('../contracts/v1/demo.json'));

  testWidgets('discussion opens public author, follows published contribution, and rechecks on return', (tester) async {
    var withdrawn = false;
    final api = CommunityApi(origin: 'http://local', send: (method, path, body, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path.startsWith('/api/v1/discussions/')) return bundle.discussion(102)!;
      if (path == '/api/v1/users/lin-an') {
        expect(token, isNull);
        return {'handle': 'lin-an', 'nickname': '林安', 'bio': '数论爱好者', 'researchAreas': ['数论'],
          'campusBadge': true, 'publicTrustLevel': 'normal', 'email': 'private@example.test', 'netPoints': -5,
          'contributions': withdrawn ? [] : [
            {'topicId': 102, 'title': '公开主题'},
            {'topicId': 999, 'title': '待审核内容', 'state': 'pending', 'visibility': 'private'}
          ]};
      }
      return {};
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.byType(HomeShell)), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('author-profile-3')), 300,
        scrollable: find.descendant(of: find.byType(DiscussionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('author-profile-3')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('author-profile-3')));
    await tester.pumpAndSettle();
    expect(find.text('林安'), findsOneWidget);
    expect(find.text('数论爱好者'), findsOneWidget);
    expect(find.textContaining('private@example.test'), findsNothing);
    expect(find.text('待审核内容'), findsNothing);
    await tester.tap(find.byKey(const Key('public-contribution-102')));
    await tester.pumpAndSettle();
    withdrawn = true;
    Navigator.of(tester.element(find.byType(DiscussionPage).last)).pop();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('public-contribution-102')), findsNothing);
    expect(find.text('还没有公开主题。'), findsOneWidget);
    Navigator.of(tester.element(find.text('林安'))).pop();
    await tester.pumpAndSettle();
    expect(tester.widget<DiscussionPage>(find.byType(DiscussionPage)).postNumber, 3);
  });

  testWidgets('own profile opens from account and a failed read can retry', (tester) async {
    var fail = true;
    final api = CommunityApi(origin: 'http://local', send: (method, path, body, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/users/lin-an') {
        if (fail) throw ApiException(503, '公开资料暂时无法读取');
        return {'handle': 'lin-an', 'nickname': '林安', 'contributions': []};
      }
      return {};
    })..token = 'a'..user = {'forumUserId': 'a', 'handle': 'lin-an'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('my-public-profile')), 300,
        scrollable: find.descendant(of: find.byType(AccountTab), matching: find.byType(Scrollable)).first);
    await tester.tap(find.byKey(const Key('my-public-profile')));
    await tester.pumpAndSettle();
    expect(find.text('公开资料暂时无法读取'), findsOneWidget);
    fail = false;
    await tester.tap(find.text('重试'));
    await tester.pumpAndSettle();
    expect(find.text('林安'), findsOneWidget);
  });

  testWidgets('late result from old service cannot revive profile after service changes', (tester) async {
    final first = Completer<Map<String, dynamic>>();
    final apiA = CommunityApi(origin: 'http://a', send: (method, path, body, token) {
      if (path == '/api/v1/users/lin-an') return first.future;
      if (path == '/api/v1/home') return Future.value({'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'});
      return Future.value(bundle.discussion(102)!);
    });
    final apiB = CommunityApi(origin: 'http://b', send: (method, path, body, token) async {
      if (path == '/api/v1/users/lin-an') throw ApiException(404, '资料已不可用');
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      return bundle.discussion(102)!;
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: apiA));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.byType(HomeShell)), bundle, 102, 3, api: apiA);
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('author-profile-3')), 300,
        scrollable: find.descendant(of: find.byType(DiscussionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('author-profile-3')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('author-profile-3')));
    await tester.pump();
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: apiB));
    await tester.pumpAndSettle();
    first.complete({'handle': 'lin-an', 'nickname': '旧服务', 'contributions': []});
    await tester.pumpAndSettle();
    expect(find.text('旧服务'), findsNothing);
    expect(find.text('资料已不可用'), findsOneWidget);
  });

  testWidgets('restoring the app reopens the public profile and reloads it', (tester) async {
    var profileReads = 0;
    final api = CommunityApi(origin: 'http://local', send: (method, path, body, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/users/lin-an') {
        profileReads++;
        return {'handle': 'lin-an', 'nickname': '林安', 'contributions': []};
      }
      return bundle.discussion(102)!;
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.byType(HomeShell)), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('author-profile-3')), 300,
        scrollable: find.descendant(of: find.byType(DiscussionPage), matching: find.byType(Scrollable)).first);
    await tester.ensureVisible(find.byKey(const Key('author-profile-3')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('author-profile-3')));
    await tester.pumpAndSettle();
    expect(find.text('林安'), findsOneWidget);
    await tester.restartAndRestore();
    await tester.pumpAndSettle();
    expect(find.text('林安'), findsOneWidget);
    expect(profileReads, greaterThanOrEqualTo(2));
  });
}
