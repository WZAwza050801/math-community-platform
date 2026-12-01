import 'package:community_app/catalog.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/read_path.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:community_app/report_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class FailingUnsentStore extends ReportStore {
  @override
  Future<String?> fingerprint(String origin, String owner, int topicId, int postNumber) async => null;
  @override
  Future<Map<String, dynamic>?> load(String origin, String owner, int topicId, int postNumber) async => null;
  @override
  Future<ReplyDraftSnapshot> loadUnsent(String origin, String owner, int topicId, int postNumber) async =>
      const ReplyDraftSnapshot(null, null);
  @override
  Future<String> saveUnsent(String origin, String owner, int topicId, int postNumber,
      {required String? rule, required String note, required String intentId, required Future<String?> expected}) async {
    throw StateError('disk unavailable');
  }
}

void main() {
  testWidgets('failed unsent save warns before closing and allows copying after expiry', (tester) async {
    final bundle = DemoBundle.loadFile('../contracts/v1/demo.json');
    final api = CommunityApi(origin: 'http://test', reportStore: FailingUnsentStore(), send: (_, path, _, _) async {
      if (path == '/api/v1/home') return {'news': bundle.news, 'topTopics': bundle.topTopics, 'topicsState': 'ok'};
      if (path == '/api/v1/discussions/102?postNumber=3') return bundle.discussion(102)!;
      if (path == '/api/v1/me/discussions/102/likes') return {'topicId': 102, 'likedPostNumbers': <int>[]};
      throw ApiException(401, '登录已失效');
    })..token = 'token-a'..user = {'forumUserId': 'a'};
    await tester.pumpWidget(CommunityApp(bundle: bundle, api: api));
    await tester.pumpAndSettle();
    openDiscussion(tester.element(find.text('数学社区')), bundle, 102, 3, api: api);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('report-floor')));
    await tester.tap(find.byKey(const Key('report-floor')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('report-note')), '尚未保存的说明');
    await tester.pumpAndSettle();
    expect(find.textContaining('举报草稿未能保存'), findsOneWidget);
    await tester.tap(find.widgetWithText(TextButton, '关闭'));
    await tester.pumpAndSettle();
    expect(find.text('举报草稿未保存'), findsOneWidget);
    await tester.tap(find.text('继续编辑'));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, '尚未保存的说明');
    await expectLater(api.getMine('/api/v1/me'), throwsA(isA<ApiException>()));
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(find.byKey(const Key('report-note'))).controller!.text, isEmpty);
    expect(find.byKey(const Key('copy-unsaved-report')), findsOneWidget);
  });
}
