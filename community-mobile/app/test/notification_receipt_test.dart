import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  for (final entry in <String, Map<String, dynamic>>{
    'empty': {},
    'wrong id': {'id': 'other', 'read': true},
    'not read': {'id': 'notice-1', 'read': false},
  }.entries) {
    testWidgets('invalid ${entry.key} receipt never opens discussion', (tester) async {
      final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
      final notice = {'id': 'notice-1', 'body': '合成通知', 'topicId': 102, 'postNumber': 3, 'read': false};
      final api = CommunityApi(origin: 'http://test', send: (_, path, _, _) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/me/notifications') return {'items': [notice]};
        if (path.endsWith('/read')) return entry.value;
        if (path.startsWith('/api/v1/discussions/')) return bundle.discussion(102)!;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'a'};
      await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
      await tester.pumpAndSettle();
      await tester.tap(find.text('我的'));
      await tester.pumpAndSettle();
      final state = tester.state(find.byType(AccountTab)) as dynamic;
      await state.loadNotifications();
      await state.openNotification(notice);
      await tester.pumpAndSettle();
      expect(find.byType(DiscussionPage), findsNothing);
      expect(state.notifications.single['read'], isFalse);
      expect(state.message, contains('尚未确认'));
    });
  }

  testWidgets('network failure keeps the notice and does not navigate', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final notice = {'id': 'notice-1', 'body': '合成通知', 'topicId': 102, 'postNumber': 3, 'read': false};
    final api = CommunityApi(origin: 'http://test', send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/notifications') return {'items': [notice]};
      if (path.endsWith('/read')) throw ApiException(0, '连接失败');
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.loadNotifications();
    await state.openNotification(notice);
    await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsNothing);
    expect(state.notifications.single['read'], isFalse);
    expect(state.message, contains('尚未确认'));
  });

  testWidgets('confirmed read resists duplicate taps and late stale list', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final notice = {'id': 'notice-1', 'body': '合成通知', 'topicId': 102, 'postNumber': 3, 'read': false};
    final delayedList = Completer<Map<String, dynamic>>();
    final receipt = Completer<Map<String, dynamic>>();
    var loads = 0;
    var marks = 0;
    final api = CommunityApi(origin: 'http://test', send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/notifications') {
        loads++;
        return loads == 2 ? delayedList.future : {'items': [notice]};
      }
      if (path.endsWith('/read')) { marks++; return receipt.future; }
      if (path.startsWith('/api/v1/discussions/')) return bundle.discussion(102)!;
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.loadNotifications();
    final stale = state.loadNotifications() as Future<void>;
    final first = state.openNotification(notice) as Future<void>;
    final duplicate = state.openNotification(notice) as Future<void>;
    expect(marks, 1);
    receipt.complete({'id': 'notice-1', 'read': true});
    await Future.wait([first, duplicate]);
    await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsOneWidget);
    delayedList.complete({'items': [notice]});
    await stale;
    await tester.pumpAndSettle();
    expect(state.notifications.single['read'], isTrue);
  });

  testWidgets('notice with invalid target is marked read without navigating', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final notice = {'id': 'notice-1', 'body': '合成通知', 'topicId': -1, 'postNumber': 3, 'read': false};
    final api = CommunityApi(origin: 'http://test', send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/notifications') return {'items': [notice]};
      if (path.endsWith('/read')) return {'id': 'notice-1', 'read': true};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.loadNotifications();
    await state.openNotification(notice);
    await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsNothing);
    expect(state.notifications.single['read'], isTrue);
    expect(state.message, contains('无法识别'));
  });

  testWidgets('notice without target is marked read without navigating', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final notice = {'id': 'notice-1', 'body': '合成通知', 'topicId': null, 'postNumber': null, 'read': false};
    final api = CommunityApi(origin: 'http://test', send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/notifications') return {'items': [notice]};
      if (path.endsWith('/read')) return {'id': 'notice-1', 'read': true};
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.loadNotifications();
    await tester.pump();
    final scroll = find.descendant(of: find.byType(AccountTab), matching: find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('notice-notice-1')), 200, scrollable: scroll);
    final tile = tester.widget<ListTile>(find.byKey(const Key('notice-notice-1')));
    expect((tile.subtitle as Text).data, '未读');
    await state.openNotification(notice);
    await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsNothing);
    expect(state.notifications.single['read'], isTrue);
    expect(state.message, contains('通知已读'));
  });

  testWidgets('a notice absent from the current list sends no request', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var marks = 0;
    final api = CommunityApi(origin: 'http://test', send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/me/notifications') return {'items': []};
      if (path.endsWith('/read')) marks++;
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(AccountTab)) as dynamic;
    await state.loadNotifications();
    await state.openNotification({'id': 'missing', 'topicId': 102, 'postNumber': 3});
    await tester.pumpAndSettle();
    expect(marks, 0);
    expect(find.byType(DiscussionPage), findsNothing);
  });
}
