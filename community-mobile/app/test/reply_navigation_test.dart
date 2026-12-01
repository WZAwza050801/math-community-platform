import 'dart:io';
import 'dart:async';
import 'dart:typed_data';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class FailingPendingReplyStore extends ReplyDraftStore {
  FailingPendingReplyStore(Directory dir) : super(directory: () async => dir);

  @override
  Future<String> save(String origin, String owner, int topicId, int postNumber,
      Map<String, dynamic> data, {required Future<String?> expected}) {
    if (data['pending'] == true) return Future.error(const FileSystemException('模拟磁盘写入失败'));
    return super.save(origin, owner, topicId, postNumber, data, expected: expected);
  }
}

void removeTempDirectory(Directory dir) {
  if (!dir.existsSync()) return;
  final resolved = Directory(dir.resolveSymbolicLinksSync());
  final temp = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
  if (resolved.parent.path != temp.path || !resolved.path.split(Platform.pathSeparator).last.startsWith('reply-navigation-')) {
    throw StateError('测试目录不在系统临时目录中');
  }
  resolved.deleteSync(recursive: true);
}

Future<void> waitForStorage(WidgetTester tester) async {
  for (var i = 0; i < 200; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    if (state.replyDiskKey != null && state.replyDiskLoading == false) {
      expect(state.replyDiskError, isNull);
      await tester.pumpAndSettle();
      return;
    }
  }
  fail('等待本机草稿读取超时');
}

Future<void> flushStorage(WidgetTester tester) async {
  final state = tester.state(find.byType(DiscussionPage)) as dynamic;
  var done = false;
  Object? error;
  (state.replyDiskRevision as Future).then((_) => done = true, onError: (Object e) { error = e; done = true; });
  for (var i = 0; i < 200 && !done; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump();
  }
  expect(error, isNull);
  expect(done, isTrue, reason: '等待本机草稿写入超时');
}

void main() {
  late DemoBundle bundle;

  setUp(() => bundle = DemoBundle.loadFile('../contracts/v1/demo.json'));

  testWidgets('cancelled selection preserves text and uploaded image survives reopening', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    const imageId = 'img-0123456789abcdef0123456789abcdef';
    var picks = 0;
    final writes = <Map<String, dynamic>>[];
    final store = ReplyDraftStore(directory: () async => dir);
    final api = CommunityApi(origin: 'http://reply-image-cancel.example', replyDraftStore: store,
      pickImage: () async => ++picks == 1 ? null : Uint8List.fromList([137, 80, 78, 71, 13, 10, 26, 10]),
      stageImage: (_, _, _) async => {'attachmentId': imageId, 'expiresAt': '2099-01-01T00:00:00Z'},
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/discussions/102/replies') {
          writes.add(Map.of(json!));
          return {'topicId': 102, 'postNumber': 12, 'state': 'published'};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    Future<void> open() async {
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await waitForStorage(tester);
    }
    await open();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '带图片的引用');
    final scroll = find.descendant(of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('pick-reply-image')), 150, scrollable: scroll);
    await tester.ensureVisible(find.byKey(const Key('pick-reply-image')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('pick-reply-image')));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).controller!.text, '带图片的引用');
    await tester.tap(find.byKey(const Key('pick-reply-image')));
    await tester.pumpAndSettle();
    await flushStorage(tester);
    final stored = await tester.runAsync(() => store.load(api.origin, 'user-a', 102, 3));
    expect(stored!.data!['attachmentId'], imageId);
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
    await tester.pumpAndSettle();
    await open();
    expect(find.text('图片已准备好，随回复一起提交。'), findsOneWidget);
    final reopenedScroll = find.descendant(of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: reopenedScroll);
    await tester.ensureVisible(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    await flushStorage(tester);
    expect(writes.single['attachmentIds'], [imageId]);
    expect(writes.single['sourceMarkdown'], '带图片的引用');
  });

  testWidgets('unknown image upload retries with the same request and can be removed', (tester) async {
    const imageId = 'img-0123456789abcdef0123456789abcdef';
    final intents = <String>[];
    final api = CommunityApi(origin: 'http://reply-a.example',
      pickImage: () async => Uint8List.fromList([137, 80, 78, 71, 13, 10, 26, 10]),
      stageImage: (intent, _, _) async {
        intents.add(intent);
        if (intents.length == 1) throw ApiException(0, '上传结果未确认');
        return {'attachmentId': imageId, 'expiresAt': '2099-01-01T00:00:00Z'};
      },
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (method == 'DELETE' && path == '/api/v1/me/attachment-drafts/$imageId') return {'removed': true};
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    final scroll = find.descendant(of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('pick-reply-image')), 150, scrollable: scroll);
    await tester.ensureVisible(find.byKey(const Key('pick-reply-image')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('pick-reply-image')));
    await tester.pumpAndSettle();
    expect(find.text('上传结果未确认'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('retry-reply-image')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('retry-reply-image')));
    await tester.pumpAndSettle();
    expect(intents, hasLength(2));
    expect(intents[0], intents[1]);
    await tester.ensureVisible(find.byKey(const Key('remove-reply-image')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('remove-reply-image')));
    await tester.pumpAndSettle();
    expect(find.text('图片已移除。'), findsOneWidget);
  });

  testWidgets('uncertain image reply restores the same image and intent before retry', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    const imageId = 'img-0123456789abcdef0123456789abcdef';
    final writes = <Map<String, dynamic>>[];
    final api = CommunityApi(origin: 'http://reply-image-uncertain.example',
      replyDraftStore: ReplyDraftStore(directory: () async => dir),
      pickImage: () async => Uint8List.fromList([137, 80, 78, 71, 13, 10, 26, 10]),
      stageImage: (_, _, _) async => {'attachmentId': imageId, 'expiresAt': '2099-01-01T00:00:00Z'},
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path.startsWith('/api/v1/me/submissions/reply/')) return {'found': false};
        if (path == '/api/v1/discussions/102/replies') {
          writes.add(Map.of(json!));
          if (writes.length == 1) throw ApiException(503, '结果未知');
          return {'topicId': 102, 'postNumber': 12, 'state': 'published'};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    Future<void> open() async {
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await waitForStorage(tester);
    }
    Future<void> tapVisible(Key key) async {
      final scroll = find.descendant(of: find.byType(DiscussionPage),
        matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
      await tester.scrollUntilVisible(find.byKey(key), 150, scrollable: scroll);
      await tester.ensureVisible(find.byKey(key));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(key));
      await tester.pumpAndSettle();
    }
    await open();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '带图待确认回复');
    await tapVisible(const Key('pick-reply-image'));
    await flushStorage(tester);
    await tapVisible(const Key('submit-quote'));
    await flushStorage(tester);
    expect(writes, hasLength(1));
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
    await tester.pumpAndSettle();
    await open();
    expect(find.text('图片已准备好，随回复一起提交。'), findsOneWidget);
    await tapVisible(const Key('submit-quote'));
    await flushStorage(tester);
    expect(writes, hasLength(2));
    expect(writes[1], writes[0]);
    expect(writes[1]['attachmentIds'], [imageId]);
  });

  testWidgets('late image upload cannot attach to a different account', (tester) async {
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://reply-a.example',
      pickImage: () async => Uint8List.fromList([137, 80, 78, 71, 13, 10, 26, 10]),
      stageImage: (_, _, _) => pending.future,
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    final scroll = find.descendant(of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('pick-reply-image')), 150, scrollable: scroll);
    await tester.ensureVisible(find.byKey(const Key('pick-reply-image')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('pick-reply-image')));
    await tester.pump();
    api.token = 'session-b';
    api.user = {'forumUserId': 'user-b'};
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    expect(state.syncReplyDraft(api), isTrue);
    pending.complete({'attachmentId': 'img-0123456789abcdef0123456789abcdef', 'expiresAt': '2099-01-01T00:00:00Z'});
    await tester.pumpAndSettle();
    expect(state.replyImageId.value, isEmpty);
    expect(find.text('图片已准备好，随回复一起提交。'), findsNothing);
  });

  testWidgets('editing an unconfirmed image reply warns and keeps text without reusing image', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    final store = ReplyDraftStore(directory: () async => dir);
    final api = CommunityApi(origin: 'http://reply-image-recovery.example', replyDraftStore: store,
      pickImage: () async => null, send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.runAsync(() => store.save(api.origin, 'user-a', 102, 3, {
      'body': '待核对的正文', 'excerpt': '原楼', 'intent': 'image-recovery-intent',
      'pending': true, 'submitted': false, 'attachmentId': 'img-0123456789abcdef0123456789abcdef',
    }, expected: Future.value(null)));
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await waitForStorage(tester);
    final scroll = find.descendant(of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('recover-reply-edit')), 150, scrollable: scroll);
    await tester.ensureVisible(find.byKey(const Key('recover-reply-edit')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('recover-reply-edit')));
    await tester.pumpAndSettle();
    expect(find.textContaining('原图片可能已用于发表，需要重新选择。'), findsOneWidget);
    await tester.tap(find.text('继续编辑'));
    await tester.pumpAndSettle();
    await flushStorage(tester);
    final saved = await tester.runAsync(() => store.load(api.origin, 'user-a', 102, 3));
    expect(saved!.data!['body'], '待核对的正文');
    expect(saved.data!['pending'], false);
    expect(saved.data!.containsKey('attachmentId'), false);
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    expect(state.replyMessage, contains('原图片需重新选择'));
  });

  testWidgets('reply draft survives leaving and reopening its discussion', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    final api = CommunityApi(origin: 'http://reply-a.example', replyDraftStore: ReplyDraftStore(directory: () async => dir), send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    Future<void> open() async {
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await waitForStorage(tester);
    }
    await open();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '跨页面保留的回复');
    await tester.pumpAndSettle();
    Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
    await tester.pumpAndSettle();
    await open();
    expect(find.byKey(const Key('quote-body')), findsOneWidget);
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).controller!.text, '跨页面保留的回复');
    await flushStorage(tester);
  });

  testWidgets('pending reply survives navigation and account change without duplicate submission', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    final writes = <Map<String, dynamic>>[];
    final queried = <String>[];
    final api = CommunityApi(origin: 'http://reply-a.example', replyDraftStore: ReplyDraftStore(directory: () async => dir), send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      if (path == '/api/v1/discussions/102/replies') {
        writes.add(Map.of(json!));
        throw ApiException(503, '结果未知');
      }
      if (path.startsWith('/api/v1/me/submissions/reply/')) {
        queried.add(Uri.decodeComponent(path.split('/').last));
        return {'found': true, 'state': 'published', 'topicId': 102, 'postNumber': 7};
      }
      return {};
    })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    Future<void> open() async {
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await waitForStorage(tester);
    }
    Future<void> close() async {
      Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
      await tester.pumpAndSettle();
    }
    await open();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '待确认的引用回复');
    final scroll = find.descendant(
      of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down),
    ).first;
    await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: scroll);
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    await flushStorage(tester);
    await tester.pumpAndSettle();
    expect(writes, hasLength(1));
    final intent = writes.single['intentId'];
    await close();
    api.token = 'session-b';
    api.user = {'forumUserId': 'user-b'};
    await open();
    expect(find.byKey(const Key('quote-body')), findsNothing);
    await close();
    api.token = 'session-a';
    api.user = {'forumUserId': 'user-a'};
    await open();
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).controller!.text, '待确认的引用回复');
    final restoredScroll = find.descendant(
      of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down),
    ).first;
    await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: restoredScroll);
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    await flushStorage(tester);
    await tester.pumpAndSettle();
    expect(queried, [intent]);
    expect(writes, hasLength(1));
    expect(find.text('回复已发布：第 7 楼。'), findsOneWidget);
    await flushStorage(tester);
  });

  testWidgets('lost reply survives expiry, another account and page reconstruction without reposting', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    final writes = <Map<String, dynamic>>[];
    final queries = <String>[];
    var revokeOnQuery = true;
    final api = CommunityApi(origin: 'http://reply-expiry.example',
      replyDraftStore: ReplyDraftStore(directory: () async => dir),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/auth/login') {
          final account = json!['email'] == 'b' ? 'b' : 'a';
          return {'token': 'new-session-$account', 'user': {'forumUserId': 'user-$account'}};
        }
        if (path == '/api/v1/discussions/102/replies') {
          writes.add(Map.of(json!));
          throw ApiException(503, '回执丢失');
        }
        if (path.startsWith('/api/v1/me/submissions/reply/')) {
          queries.add(Uri.decodeComponent(path.split('/').last));
          if (revokeOnQuery) {
            revokeOnQuery = false;
            throw ApiException(401, '会话已失效');
          }
          return {'found': true, 'state': 'published', 'topicId': 102, 'postNumber': 7};
        }
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    Future<void> open() async {
      openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
      await tester.pumpAndSettle();
      await waitForStorage(tester);
    }
    Future<void> close() async {
      Navigator.of(tester.element(find.byType(DiscussionPage))).pop();
      await tester.pumpAndSettle();
    }
    Future<void> sendReply() async {
      final scroll = find.descendant(of: find.byType(DiscussionPage),
        matching: find.byWidgetPredicate((w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
      await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: scroll);
      await tester.tap(find.byKey(const Key('submit-quote')));
      await tester.pumpAndSettle();
      await flushStorage(tester);
      await tester.pumpAndSettle();
    }

    await open();
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '失效后恢复的回复');
    await sendReply();
    expect(writes, hasLength(1));
    final intent = writes.single['intentId'];
    await sendReply();
    expect(api.token, isNull);
    expect(queries, [intent]);
    expect(find.byKey(const Key('quote-body')), findsNothing);
    await close();
    await api.login('b', 'password');
    await open();
    expect(find.byKey(const Key('quote-body')), findsNothing);
    await close();
    await api.login('a', 'password');
    await open();
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).controller!.text, '失效后恢复的回复');
    await sendReply();
    expect(queries, [intent, intent]);
    expect(writes, hasLength(1));
    expect(find.text('回复已发布：第 7 楼。'), findsOneWidget);
  });

  testWidgets('failed local pending save prevents posting a reply', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    var writes = 0;
    final api = CommunityApi(origin: 'http://reply-failing.example', replyDraftStore: FailingPendingReplyStore(dir),
      send: (method, path, json, token) async {
        if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
        if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
        if (path == '/api/v1/discussions/102/replies') writes++;
        return {};
      })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await waitForStorage(tester);
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '需要保存的内容');
    await tester.pumpAndSettle();
    await flushStorage(tester);
    final scroll = find.descendant(
      of: find.byType(DiscussionPage),
      matching: find.byWidgetPredicate((widget) => widget is Scrollable && widget.axisDirection == AxisDirection.down),
    ).first;
    await tester.scrollUntilVisible(find.byKey(const Key('submit-quote')), 150, scrollable: scroll);
    await tester.tap(find.byKey(const Key('submit-quote')));
    await tester.pumpAndSettle();
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(writes, 0);
    expect(find.text('回复未能安全保存，请检查本机存储后重试。'), findsWidgets);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('回复尚未保存'), findsOneWidget);
    await tester.tap(find.text('继续编辑'));
    await tester.pumpAndSettle();
    expect(find.byType(DiscussionPage), findsOneWidget);
  });

  testWidgets('draft survives app destruction and new API and storage instances', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    Future<Map<String, dynamic>> send(String method, String path, Map<String, dynamic>? json, String? token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      return {};
    }
    CommunityApi newApi() => CommunityApi(origin: 'http://restart.example', send: send,
      replyDraftStore: ReplyDraftStore(directory: () async => dir))
      ..token = 'session-a'..user = {'forumUserId': 'user-a'};
    var api = newApi();
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await waitForStorage(tester);
    await tester.tap(find.byKey(const Key('quote-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('quote-body')), '新实例恢复的内容');
    await tester.pumpAndSettle();
    await flushStorage(tester);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpAndSettle();
    api = newApi();
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await waitForStorage(tester);
    expect(tester.widget<TextField>(find.byKey(const Key('quote-body'))).controller!.text, '新实例恢复的内容');
    await flushStorage(tester);
  });

  testWidgets('account closure removes only the closed account reply drafts', (tester) async {
    final dir = Directory.systemTemp.createTempSync('reply-navigation-');
    addTearDown(() => removeTempDirectory(dir));
    const origin = 'http://closure.example';
    final store = ReplyDraftStore(directory: () async => dir);
    const draft = {'body': '私有草稿', 'excerpt': '原文', 'intent': 'reply-id', 'pending': true, 'submitted': false};
    await tester.runAsync(() async {
      await store.save(origin, 'user-a', 102, 3, draft, expected: Future.value(null));
      await store.save(origin, 'user-a', 102, 4, draft, expected: Future.value(null));
      await store.save(origin, 'user-b', 102, 3, draft, expected: Future.value(null));
      await store.save('http://other.example', 'user-a', 102, 3, draft, expected: Future.value(null));
    });
    var closures = 0;
    final api = CommunityApi(origin: origin, replyDraftStore: store, send: (method, path, json, token) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/account/closure') { closures++; return {'closureId': 'closed-a'}; }
      return {'items': []};
    })..token = 'session-a'..user = {'forumUserId': 'user-a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.text('我的'));
    await tester.pumpAndSettle();
    final scroll = find.descendant(of: find.byType(AccountTab),
      matching: find.byWidgetPredicate((w) => w is Scrollable && w.axisDirection == AxisDirection.down)).first;
    await tester.scrollUntilVisible(find.byKey(const Key('closure-confirmation')), 350, scrollable: scroll);
    await tester.enterText(find.byKey(const Key('closure-confirmation')), '注销社区账号');
    await tester.scrollUntilVisible(find.byKey(const Key('close-account')), 200, scrollable: scroll);
    await tester.tap(find.byKey(const Key('close-account')));
    await tester.pumpAndSettle();
    expect(closures, 1);
    final accountState = tester.state(find.byType(AccountTab)) as dynamic;
    for (var i = 0; i < 200 && !(accountState.message as String).contains('注销回执 closed-a'); i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await tester.pump();
    }
    await tester.drag(scroll, const Offset(0, 5000));
    await tester.pumpAndSettle();
    expect(find.textContaining('注销回执 closed-a'), findsOneWidget);
    final records = await tester.runAsync(() async => [
      await store.load(origin, 'user-a', 102, 3),
      await store.load(origin, 'user-a', 102, 4),
      await store.load(origin, 'user-b', 102, 3),
      await store.load('http://other.example', 'user-a', 102, 3),
    ]);
    expect(records![0].data, isNull);
    expect(records[1].data, isNull);
    expect(records[2].data, draft);
    expect(records[3].data, draft);
  });
}
