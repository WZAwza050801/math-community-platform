import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';

class DelayedReplyStore extends ReplyDraftStore {
  DelayedReplyStore({this.next = const ReplyDraftSnapshot(null, null)});
  final firstLoad = Completer<ReplyDraftSnapshot>();
  final ReplyDraftSnapshot next;
  int loads = 0;

  @override
  Future<ReplyDraftSnapshot> load(String origin, String owner, int topicId, int postNumber) {
    loads++;
    if (loads == 1) return firstLoad.future;
    return Future.value(next);
  }
}

void main() {
  testWidgets('reply storage reloads after expiry interrupts its first read', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final store = DelayedReplyStore();
    final api = CommunityApi(origin: 'http://localhost', replyDraftStore: store, send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      if (path == '/api/v1/me/discussions/102/likes') return {'topicId': 102, 'likedPostNumbers': <int>[]};
      if (path == '/api/v1/auth/login') return {'token': 'new-token', 'user': {'forumUserId': 'a'}};
      throw ApiException(401, '登录已失效');
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    expect(store.loads, 1);
    expect(state.replyDiskLoading, isTrue);
    await expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    await tester.pumpAndSettle();
    store.firstLoad.complete(const ReplyDraftSnapshot(null, null));
    await tester.pumpAndSettle();
    await api.login('a', 'password');
    await state.reload();
    await tester.pumpAndSettle();
    expect(store.loads, 2);
    expect(state.replyDiskLoading, isFalse);
  });

  testWidgets('a late pre-expiry disk read cannot overwrite the reloaded reply', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    const newDraft = {'body': '有效回复', 'excerpt': '引用', 'intent': 'new-intent', 'pending': true, 'submitted': false};
    const oldDraft = {'body': '过期回复', 'excerpt': '引用', 'intent': 'old-intent', 'pending': true, 'submitted': false};
    final store = DelayedReplyStore(next: const ReplyDraftSnapshot(newDraft, 'new-revision'));
    final api = CommunityApi(origin: 'http://localhost', replyDraftStore: store, send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      if (path == '/api/v1/me/discussions/102/likes') return {'topicId': 102, 'likedPostNumbers': <int>[]};
      if (path == '/api/v1/auth/login') return {'token': 'new-token', 'user': {'forumUserId': 'a'}};
      throw ApiException(401, '登录已失效');
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    final state = tester.state(find.byType(DiscussionPage)) as dynamic;
    expect(store.loads, 1);
    await expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    await tester.pumpAndSettle();
    await api.login('a', 'password');
    await state.reload();
    await tester.pumpAndSettle();
    expect(store.loads, 2);
    expect(state.replyBody.value.text, '有效回复');
    store.firstLoad.complete(const ReplyDraftSnapshot(oldDraft, 'old-revision'));
    await tester.pumpAndSettle();
    expect(state.replyBody.value.text, '有效回复');
    expect(state.replyIntent.value, 'new-intent');
  });
}
