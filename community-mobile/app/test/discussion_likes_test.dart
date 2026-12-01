import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets('discussion type disappears when the topic is withdrawn', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    var withdrawn = false;
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path.startsWith('/api/v1/news/')) {
        final item = bundle.news.firstWhere((row) => row['slug'] == 'news-demo-01');
        return {...item, 'body': item['summary'], 'byline': '合成编辑', 'sourceUrl': 'https://example.test/source',
          'problemUids': ['Q-A'], 'discussion': {'topicId': 102, 'postNumber': 3}};
      }
      if (path.startsWith('/api/v1/discussions/')) {
        if (withdrawn) throw ApiException(404, '讨论已撤下');
        final data = bundle.discussion(102)!;
        return {...data, 'topic': {...data['topic'] as Map<String, dynamic>, 'topicKind': 'proof_attempt'}};
      }
      return {};
    });
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api)); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01'))); await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor'))); await tester.pumpAndSettle();
    expect(find.text('证明尝试'), findsOneWidget);
    withdrawn = true;
    await (tester.state(find.byType(DiscussionPage)) as dynamic).reload(); await tester.pumpAndSettle();
    expect(find.text('证明尝试'), findsNothing);
    expect(find.text('讨论已撤下'), findsOneWidget);
  });
  testWidgets('private state is shown only for its owner and an old response is ignored', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final replies = <Completer<Map<String, dynamic>>>[];
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/me/discussions/102/likes') {
        final reply = Completer<Map<String, dynamic>>();
        replies.add(reply);
        return reply.future;
      }
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path.startsWith('/api/v1/news/')) {
        final item = bundle.news.firstWhere((row) => row['slug'] == 'news-demo-01');
        return {...item, 'body': item['summary'], 'byline': '合成编辑', 'sourceUrl': 'https://example.test/source',
          'problemUids': ['Q-A'], 'discussion': {'topicId': 102, 'postNumber': 3}};
      }
      if (path.startsWith('/api/v1/discussions/')) return bundle.discussion(102)!;
      return {};
    })..token = 'token-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    expect(replies.length, 1);
    api.token = 'token-b';
    api.user = {'forumUserId': 'user-b'};
    replies.first.complete({'topicId': 102, 'likedPostNumbers': [3]});
    await tester.pumpAndSettle();
    expect(find.textContaining('你已赞同'), findsNothing);
    expect(find.textContaining('你尚未赞同'), findsNothing);
  });

  testWidgets('current account sees the server confirmed status', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/me/discussions/102/likes') return {'topicId': 102, 'likedPostNumbers': [3]};
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path.startsWith('/api/v1/news/')) {
        final item = bundle.news.firstWhere((row) => row['slug'] == 'news-demo-01');
        return {...item, 'body': item['summary'], 'byline': '合成编辑', 'sourceUrl': 'https://example.test/source',
          'problemUids': ['Q-A'], 'discussion': {'topicId': 102, 'postNumber': 3}};
      }
      if (path.startsWith('/api/v1/discussions/')) return bundle.discussion(102)!;
      return {};
    })..token = 'token-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('like-floor')));
    expect(find.textContaining('你已赞同'), findsOneWidget);
  });

  testWidgets('missing private-state data is not presented as not liked', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path == '/api/v1/me/discussions/102/likes') return {};
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path.startsWith('/api/v1/news/')) {
        final item = bundle.news.firstWhere((row) => row['slug'] == 'news-demo-01');
        return {...item, 'body': item['summary'], 'byline': '合成编辑', 'sourceUrl': 'https://example.test/source',
          'problemUids': ['Q-A'], 'discussion': {'topicId': 102, 'postNumber': 3}};
      }
      if (path.startsWith('/api/v1/discussions/')) return bundle.discussion(102)!;
      return {};
    })..token = 'token-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('like-floor')));
    expect(find.textContaining('赞同状态暂不可用'), findsOneWidget);
    expect(find.textContaining('你尚未赞同'), findsNothing);
  });

  testWidgets('explicit like and unlike do not overlap and stale account results stay hidden', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final requests = <Map<String, dynamic>>[];
    Completer<Map<String, dynamic>>? pending;
    final api = CommunityApi(origin: 'http://127.0.0.1', send: (method, path, json, token) async {
      if (path.endsWith('/like')) {
        requests.add({...?json});
        pending = Completer<Map<String, dynamic>>();
        return pending!.future;
      }
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path.startsWith('/api/v1/news/')) {
        final item = bundle.news.firstWhere((row) => row['slug'] == 'news-demo-01');
        return {...item, 'body': item['summary'], 'byline': '合成编辑', 'sourceUrl': 'https://example.test/source',
          'problemUids': ['Q-A'], 'discussion': {'topicId': 102, 'postNumber': 3}};
      }
      if (path.startsWith('/api/v1/discussions/')) return bundle.discussion(102)!;
      return {};
    })..token = 'token-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('news-news-demo-01')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('open-floor')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('like-floor')));
    await tester.tap(find.byKey(const Key('like-floor')));
    await tester.pump();
    expect(requests.single['desired'], true);
    await tester.ensureVisible(find.byKey(const Key('unlike-floor')));
    await tester.tap(find.byKey(const Key('unlike-floor')));
    await tester.pump();
    expect(requests.length, 1);
    pending!.complete({'liked': true, 'likeCount': 1});
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('unlike-floor')));
    await tester.tap(find.byKey(const Key('unlike-floor')));
    await tester.pump();
    expect(requests.last['desired'], false);
    api.token = 'token-b';
    api.user = {'forumUserId': 'user-b'};
    pending!.complete({'liked': false, 'likeCount': 43});
    await tester.pumpAndSettle();
    expect(find.textContaining('43'), findsNothing);
  });
}
