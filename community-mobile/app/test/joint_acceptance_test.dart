import 'dart:io';

import 'package:community_app/attachments.dart';
import 'package:community_app/community_api.dart';
import 'package:flutter_test/flutter_test.dart';

const _miniTitle = '小程序跨端验收证明';
const _appTitle = 'Flutter 跨端验收证明';
const _appIntentId = 'joint-app-proof-01';

void main() {
  final origin = Platform.environment['COMMUNITY_ORIGIN'] ?? '';
  final miniTopicId =
      int.tryParse(Platform.environment['COMMUNITY_MINI_TOPIC_ID'] ?? '') ?? -1;
  final imageId = Platform.environment['COMMUNITY_IMAGE_ID'] ?? '';
  final imageFloor = int.tryParse(Platform.environment['COMMUNITY_IMAGE_FLOOR'] ?? '') ?? -1;
  final adjustmentId = Platform.environment['COMMUNITY_ADJUSTMENT_DECISION'] ?? '';

  test(
    'Flutter reads the Mini Program post and writes a post the Mini Program can read',
    () async {
      final api = CommunityApi(origin: origin);
      final login = await api.login(
        'lin.an@campus.example',
        'fixture-password',
      );
      expect((login['user'] as Map<String, dynamic>)['forumUserId'], 'user-a');

      final home = await api.getPublic('/api/v1/home');
      expect(
        (home['topTopics'] as List)
            .map((item) => (item as Map<String, dynamic>)['id'])
            .take(10)
            .toList(),
        [102, 101, 103, 104, 105, 106, 107, 108, 109, 110],
      );

      final floor = await api.getPublic('/api/v1/discussions/102?postNumber=3');
      expect(floor['targetPostNumber'], 3);
      expect(floor['targetState'], 'visible');
      final third = (floor['posts'] as List)
          .cast<Map<String, dynamic>>()
          .firstWhere((post) => post['postNumber'] == 3);
      expect((third['attachments'] as List).map((item) => item['id']).toList(),
          ['demo-image-1', 'demo-pdf-1']);
      expect((third['sourceMarkdown'] as String).contains('仍需紧性假设'), isTrue);
      expect(third['likeCount'], 1);
      final myLikes = await api.getMyDiscussionLikes(102);
      expect(myLikes['topicId'], 102);
      expect(myLikes['likedPostNumbers'], contains(3));
      final duplicateLike = await api.likeFloor(topicId: 102, postNumber: 3, desired: true);
      expect(duplicateLike['likeCount'], 1);
      final unlike = await api.likeFloor(topicId: 102, postNumber: 3, desired: false);
      expect(unlike['liked'], false);
      expect(unlike['likeCount'], 0);
      expect((await api.getMyDiscussionLikes(102))['likedPostNumbers'], isNot(contains(3)));
      final imagePost = (floor['posts'] as List).cast<Map<String, dynamic>>()
          .firstWhere((post) => post['postNumber'] == imageFloor);
      final image = publicAttachments(imagePost['attachments']).single;
      expect(image.id, imageId);
      final imageBytes = await api.getPublicAttachment(image.path, image.mediaType);
      expect(imageBytes.take(8).toList(), [137, 80, 78, 71, 13, 10, 26, 10]);
      final blocks = (third['blocks'] as List).cast<Map<String, dynamic>>();
      expect(blocks.any((block) => block['type'] == 'code' && (block['text'] as String).contains('pending')), isTrue);
      expect(blocks.any((block) => block['type'] == 'formula' && (block['text'] as String).contains('pmatrix')), isTrue);

      final problem = await api.getPublic('/api/v1/problems/Q-A');
      expect(problem['problemUid'], 'Q-A');
      expect(problem['overallStatus'], 'pending_verification');
      expect((problem['discussions'] as List).map((item) =>
          [(item as Map)['topicId'], item['postNumber']]).toList(), [[101, 1], [102, 3]]);
      final source = await api.getPublic('/api/v1/sources/source-01');
      expect(source['id'], 'source-01');
      expect(source['problemUid'], problem['problemUid']);

      final reports = await api.getMine('/api/v1/me/reports');
      expect((reports['items'] as List).any((item) => item['topicId'] == 102 &&
          item['postNumber'] == 2 && item['status'] == 'processed'), isTrue);
      expect(reports.toString(), isNot(contains('联合验收合成举报')));
      final reportNotice = (await api.getMine('/api/v1/me/notifications'))['items'] as List;
      expect(reportNotice.any((item) => item['body'].toString().contains('你的举报') &&
          item['body'].toString().contains('已处理') && item['topicId'] == null), isTrue);
      final mine = await api.getMine('/api/v1/me/posts');
      final miniPost = (mine['topics'] as List)
          .cast<Map<String, dynamic>>()
          .firstWhere((topic) => topic['topicId'] == miniTopicId);
      expect(miniPost['title'], _miniTitle);
      expect(miniPost['topicKind'], 'proof_attempt');
      final miniStatus = await api.submissionStatus(
        kind: 'topic',
        intentId: 'joint-mini-proof-01',
      );
      expect(miniStatus['found'], isTrue);
      expect(miniStatus['topicId'], miniTopicId);
      expect(miniStatus['topicKind'], 'proof_attempt');

      final statusBeforeAppProof = await api.submissionStatus(
        kind: 'topic',
        intentId: _appIntentId,
      );
      expect(statusBeforeAppProof['found'], isFalse);

      final first = await api.createProof(
        title: _appTitle,
        sourceMarkdown: '联合验收合成证明：由 Flutter API 客户端创建。',
        problemUid: 'Q-A',
        topicKind: 'proof_attempt',
        intentId: _appIntentId,
      );
      expect(first['state'], 'pending');
      expect(first['topicKind'], 'proof_attempt');
      final appStatus = await api.submissionStatus(
        kind: 'topic',
        intentId: _appIntentId,
      );
      expect(appStatus['found'], isTrue);
      expect(appStatus['topicId'], first['topicId']);
      expect(appStatus['state'], 'pending');
      expect(appStatus['topicKind'], 'proof_attempt');
      final retryApi = CommunityApi(origin: origin);
      final retryLogin = await retryApi.login(
        'lin.an@campus.example',
        'fixture-password',
      );
      expect(
        (retryLogin['user'] as Map<String, dynamic>)['forumUserId'],
        'user-a',
      );
      final retry = await retryApi.createProof(
        title: _appTitle,
        sourceMarkdown: '联合验收合成证明：由 Flutter API 客户端创建。',
        problemUid: 'Q-A',
        topicKind: 'proof_attempt',
        intentId: _appIntentId,
      );
      expect(retry['topicId'], first['topicId']);
      expect(
        (await api.getPublic('/api/v1/problems/Q-A'))['overallStatus'],
        'pending_verification',
      );
      final syntheticPng = await File('../../community-web/site_app/demo_attachments/synthetic-plot.png').readAsBytes();
      final stagedImage = await api.stageReplyImage(bytes: syntheticPng,
        intentId: 'joint-flutter-image-stage', tokenSnapshot: api.token!);
      final uploadedId = stagedImage['attachmentId'] as String;
      final imageReply = await api.quoteFloor(topicId: 102, postNumber: 3, excerpt: '仍需紧性假设',
        sourceMarkdown: 'Flutter 合成带图引用回复', intentId: 'joint-flutter-image-reply', attachmentId: uploadedId);
      final imageRetry = await api.quoteFloor(topicId: 102, postNumber: 3, excerpt: '仍需紧性假设',
        sourceMarkdown: 'Flutter 合成带图引用回复', intentId: 'joint-flutter-image-reply', attachmentId: uploadedId);
      expect(imageRetry['postNumber'], imageReply['postNumber']);
      final subjectApi = CommunityApi(origin: origin);
      await subjectApi.login('qiao.bei@outside.example', 'fixture-password');
      final blocked = await subjectApi.blockUser('lin-an');
      expect(blocked['blocked'], isTrue);
      final hiddenFeed = await subjectApi.getMine('/api/v1/me/feed');
      expect((hiddenFeed['items'] as List).any((item) => item['id'] == 102), isFalse);
      final blockedList = await subjectApi.getMine('/api/v1/me/blocks');
      expect((blockedList['items'] as List).any((item) => item['handle'] == 'lin-an'), isTrue);
      expect((await subjectApi.getPublic('/api/v1/discussions/102?postNumber=3'))['targetState'], 'visible');
      expect((await subjectApi.unblockUser('lin-an'))['blocked'], isFalse);
      final restoredFeed = await subjectApi.getMine('/api/v1/me/feed');
      expect((restoredFeed['items'] as List).any((item) => item['id'] == 102), isTrue);
      final reputation = await subjectApi.getMine('/api/v1/me/reputation');
      final adjusted = (reputation['entries'] as List).cast<Map<String, dynamic>>()
          .firstWhere((entry) => entry['decisionId'] == adjustmentId);
      expect(adjusted['pointsDelta'], -3);
      expect(adjusted['effectivePointsDelta'], -1);
      expect(reputation['netPoints'], 9);
    },
    skip: origin.isEmpty || miniTopicId < 1 || imageId.isEmpty || imageFloor < 1 || adjustmentId.isEmpty
        ? 'Run via scripts/joint_acceptance.mjs with an isolated shared API.'
        : false,
    timeout: const Timeout(Duration(seconds: 30)),
  );
}
