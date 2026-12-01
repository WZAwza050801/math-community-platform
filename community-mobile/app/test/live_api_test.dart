import 'dart:convert';
import 'dart:io';

import 'package:community_app/community_api.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('app login and proof use the same topic id as the website', () async {
    final port = await _freePort();
    final origin = 'http://127.0.0.1:$port';
    final db = File('${Directory.systemTemp.path}/community-app-$port.sqlite');
    if (db.existsSync()) db.deleteSync();
    final web = Directory('../../community-web').absolute.path;
    final process = await Process.start(
      'uv',
      ['run', 'uvicorn', 'site_app.main:app', '--host', '127.0.0.1', '--port', '$port'],
      workingDirectory: web,
      environment: {
        ...Platform.environment,
        'SITE_ENV': 'test',
        'DEMO_FIXTURES': '1',
        'COMMUNITY_DB': db.path,
        'SESSION_SECRET': 'isolation-secret-app',
        'PUBLIC_ORIGIN': origin,
      },
    );
    final serverLog = StringBuffer();
    process.stdout.listen((bytes) => serverLog.write(utf8.decode(bytes, allowMalformed: true)));
    process.stderr.listen((bytes) => serverLog.write(utf8.decode(bytes, allowMalformed: true)));
    try {
      await _within(_waitLive(origin));
      final webAuthor = CommunityApi(origin: origin);
      final appAuthor = CommunityApi(origin: origin);
      await _within(webAuthor.login('lin.an@campus.example', 'fixture-password'));
      await _within(appAuthor.login('lin.an@campus.example', 'fixture-password'));
      expect(webAuthor.user!['forumUserId'], 'user-a');
      expect(appAuthor.user!['forumUserId'], webAuthor.user!['forumUserId']);
      final first = await _within(webAuthor.createProof(
        title: 'App 上讲解的证明',
        sourceMarkdown: '紧性假设用于取极限。',
        intentId: 'app-proof-intent-01',
        problemUid: 'Q-A',
      ));
      final again = await _within(appAuthor.createProof(
        title: 'App 上讲解的证明',
        sourceMarkdown: '紧性假设用于取极限。',
        intentId: 'app-proof-intent-01',
        problemUid: 'Q-A',
      ));
      expect(first['state'], 'pending');
      expect(again['topicId'], first['topicId']);
      final questioner = CommunityApi(origin: origin);
      await _within(questioner.login('qiao.bei@outside.example', 'fixture-password'));
      final quoteStatusBefore = await _within(questioner.submissionStatus(
        kind: 'reply',
        intentId: 'app-quote-intent-01',
      ));
      expect(quoteStatusBefore['found'], isFalse);
      final quote = await _within(questioner.quoteFloor(
        topicId: 102,
        postNumber: 3,
        excerpt: '仍需紧性假设',
        sourceMarkdown: '这一步是否还需要紧性假设？',
        intentId: 'app-quote-intent-01',
      ));
      expect(quote['state'], 'published');
      // Model an accepted reply whose response was lost before the session expired.
      final staleToken = questioner.token;
      final staleUser = questioner.user;
      await _within(questioner.logout());
      questioner.token = staleToken;
      questioner.user = staleUser;
      await expectLater(
        _within(questioner.submissionStatus(kind: 'reply', intentId: 'app-quote-intent-01')),
        throwsA(isA<ApiException>().having((error) => error.status, 'status', 401)),
      );
      expect(questioner.token, isNull);
      await _within(questioner.login('qiao.bei@outside.example', 'fixture-password'));
      final quoteStatus = await _within(questioner.submissionStatus(
        kind: 'reply',
        intentId: 'app-quote-intent-01',
      ));
      expect(quoteStatus['found'], isTrue);
      expect(quoteStatus['postNumber'], quote['postNumber']);
      final quoteRetry = await _within(questioner.quoteFloor(
        topicId: 102,
        postNumber: 3,
        excerpt: '仍需紧性假设',
        sourceMarkdown: '这一步是否还需要紧性假设？',
        intentId: 'app-quote-intent-01',
      ));
      expect(quoteRetry['postNumber'], quote['postNumber']);
      final floor = await _within(questioner.getPublic('/api/v1/discussions/102?postNumber=3'));
      final posts = (floor['posts'] as List).cast<Map<String, dynamic>>();
      final reply = posts.firstWhere((post) => post['postNumber'] == quote['postNumber']);
      expect((reply['quoteRef'] as Map<String, dynamic>)['postNumber'], 3);
      final myPosts = await _within(questioner.getMyPosts());
      final listedReply = (myPosts['replies'] as List)
          .cast<Map<String, dynamic>>()
          .singleWhere((item) => item['postNumber'] == quote['postNumber']);
      expect(listedReply['topicId'], 102);
      expect(listedReply['topicTitle'], isNotEmpty);
      expect(listedReply['state'], 'published');
      expect(listedReply['sourceMarkdown'], '这一步是否还需要紧性假设？');
      final inbox = await _within(webAuthor.getMine('/api/v1/me/notifications'));
      final notice = (inbox['items'] as List)
          .cast<Map<String, dynamic>>()
          .firstWhere((item) => (item['body'] as String).contains('引用'));
      expect(notice['read'], false);
      expect(notice['topicId'], 102);
      expect(notice['postNumber'], quote['postNumber']);
      final notificationId = notice['id'] as String;
      final readReceipt = await _within(webAuthor.markNotificationRead(notificationId));
      expect(readReceipt['id'], notificationId);
      expect(readReceipt['read'], isTrue);
      final repeatedRead = await _within(webAuthor.markNotificationRead(notificationId));
      expect(repeatedRead['id'], notificationId);
      expect(repeatedRead['read'], isTrue);
      final reread = await _within(webAuthor.getMine('/api/v1/me/notifications'));
      expect(
        (reread['items'] as List).cast<Map<String, dynamic>>().firstWhere((item) => item['id'] == notice['id'])['read'],
        true,
      );
      await _within(webAuthor.updateProfile(
        nickname: '林安 App 名',
        bio: 'App 上的公开简介',
        researchAreas: const ['数论'],
        campusBadgeVisible: true,
      ));
      final public = await _within(questioner.getPublic('/api/v1/users/lin-an'));
      expect(public['nickname'], '林安 App 名');
      expect(public['campusBadge'], true);
      expect(jsonEncode(public).contains('netPoints'), isFalse);
      final problem = await _within(questioner.getPublic('/api/v1/problems/Q-A'));
      expect(problem['problemUid'], 'Q-A');
      expect(problem['overallStatus'], 'pending_verification');
      final evidence = (problem['events'] as List).cast<Map<String, dynamic>>();
      final special = evidence.singleWhere((event) => event['id'] == 'E2');
      expect(special['scopeLabel'], '特例');
      expect(special['verificationStatusLabel'], '已接纳');
      expect(special['safeSourceHref'], '/sources/source-02');
      expect(special['supersededByIds'], ['E3']);
      expect(evidence.singleWhere((event) => event['id'] == 'E3')['typeLabel'], '撤回');
      final firstProblems = await _within(questioner.getPublic('/api/v1/problems?limit=1'));
      final firstProblemId = ((firstProblems['items'] as List).single as Map)['problemUid'];
      final nextCursor = firstProblems['nextCursor'] as String;
      final nextProblems = await _within(questioner.getPublic('/api/v1/problems?limit=1&cursor=${Uri.encodeQueryComponent(nextCursor)}'));
      final nextProblemId = ((nextProblems['items'] as List).single as Map)['problemUid'];
      expect(nextProblemId, isNot(firstProblemId));
      final reporter = CommunityApi(origin: origin);
      await _within(reporter.login('lin.an@campus.example', 'fixture-password'));
      final report = await _within(reporter.reportFloor(
        topicId: 102,
        postNumber: 2,
        note: '这是行为问题，不是数学质疑。',
        intentId: 'app-report-intent-01',
      ));
      expect(report['pointsChanged'], false);
      final receipt = await _within(reporter.submissionStatus(kind: 'report', intentId: 'app-report-intent-01'));
      expect(receipt, {'found': true, 'kind': 'report', 'reportId': report['reportId']});
      final otherReceipt = await _within(questioner.submissionStatus(kind: 'report', intentId: 'app-report-intent-01'));
      expect(otherReceipt, {'found': false});
      final before = await _within(questioner.getMine('/api/v1/me/reputation'));
      expect(before['netPoints'], 10);
      final staff = CommunityApi(origin: origin);
      await _within(staff.login('s1@campus.example', 'fixture-password'));
      final decision = await _within(staff.decideReport(
        reportId: report['reportId'] as String,
        reason: 'App 隔离扣分理由-仅本人',
        expectedVersion: 1,
        intentId: 'app-decide-intent-01',
      ));
      final penalized = await _within(questioner.getMine('/api/v1/me/reputation'));
      expect(penalized['netPoints'], 7);
      final publicProfile = await _within(questioner.getPublic('/api/v1/users/qiao-bei'));
      expect(jsonEncode(publicProfile).contains('App 隔离扣分理由-仅本人'), isFalse);
      final appeal = await _within(questioner.appeal(
        decisionId: decision['decisionId'] as String,
        reason: '请另一位站务复核。',
      ));
      try {
        await _within(staff.reviewAppeal(
          appealId: appeal['appealId'] as String,
          outcome: 'reverse',
          reason: '原处理人不能复核',
          expectedVersion: 1,
          intentId: 'app-bad-appeal-01',
        ));
        fail('原处理人不应复核成功');
      } on ApiException catch (error) {
        expect(error.status, 403);
      }
      final reviewer = CommunityApi(origin: origin);
      await _within(reviewer.login('s2@campus.example', 'fixture-password'));
      await _within(reviewer.reviewAppeal(
        appealId: appeal['appealId'] as String,
        outcome: 'reverse',
        reason: '撤销这一笔。',
        expectedVersion: 1,
        intentId: 'app-reverse-intent-01',
      ));
      final restored = await _within(questioner.getMine('/api/v1/me/reputation'));
      expect(restored['netPoints'], 10);
    } catch (error) {
      final text = serverLog.toString();
      final tail = text.length <= 1200 ? text : text.substring(text.length - 1200);
      throw TestFailure('$error\n$tail');
    } finally {
      await Process.run('taskkill', ['/PID', '${process.pid}', '/T', '/F']);
      for (var attempt = 0; attempt < 10; attempt += 1) {
        try {
          if (db.existsSync()) db.deleteSync();
          break;
        } on FileSystemException {
          await Future<void>.delayed(const Duration(milliseconds: 100));
        }
      }
    }
  }, timeout: const Timeout(Duration(minutes: 2)));

  test('app reads and resubmits a returned draft across staff review', () async {
    final port = await _freePort();
    final origin = 'http://127.0.0.1:$port';
    final db = File('${Directory.systemTemp.path}/community-app-revision-$port.sqlite');
    if (db.existsSync()) db.deleteSync();
    final web = Directory('../../community-web').absolute.path;
    final process = await Process.start(
      'uv',
      ['run', 'uvicorn', 'site_app.main:app', '--host', '127.0.0.1', '--port', '$port'],
      workingDirectory: web,
      environment: {
        ...Platform.environment,
        'SITE_ENV': 'test',
        'DEMO_FIXTURES': '1',
        'COMMUNITY_DB': db.path,
        'SESSION_SECRET': 'isolation-secret-app-revision',
        'PUBLIC_ORIGIN': origin,
      },
    );
    final serverLog = StringBuffer();
    process.stdout.listen((bytes) => serverLog.write(utf8.decode(bytes, allowMalformed: true)));
    process.stderr.listen((bytes) => serverLog.write(utf8.decode(bytes, allowMalformed: true)));
    try {
      await _within(_waitLive(origin));
      final author = CommunityApi(origin: origin);
      await _within(author.login('lin.an@campus.example', 'fixture-password'));
      final originalBody = '原稿保留公式：\$x^2+y^2\$。';
      final created = await _within(author.createProof(
        title: '退回稿跨端修订验收',
        sourceMarkdown: originalBody,
        intentId: 'app-revision-topic-01',
      ));
      final topicId = created['topicId'] as int;
      final reviewer = CommunityApi(origin: origin);
      await _within(reviewer.login('s1@campus.example', 'fixture-password'));
      await _within(_authorizedPost(origin, reviewer.token!,
        '/api/v1/staff/topics/$topicId/decision', {
          'action': 'return',
          'reason': '请补充证明中使用的关键假设。',
          'expectedVersion': 1,
          'intentId': 'app-revision-return-01',
        }));

      final mine = await _within(author.getMyPosts());
      final returned = (mine['topics'] as List)
          .cast<Map<String, dynamic>>()
          .singleWhere((topic) => topic['topicId'] == topicId);
      expect(returned['state'], 'needs_revision');
      expect(returned['reviewReason'], '请补充证明中使用的关键假设。');
      expect(returned['sourceMarkdown'], originalBody);
      final reader = CommunityApi(origin: origin);
      await _within(reader.login('qiao.bei@outside.example', 'fixture-password'));
      final hidden = await _within(reader.getMyPosts());
      expect((hidden['topics'] as List).any(
        (topic) => (topic as Map<String, dynamic>)['topicId'] == topicId,
      ), isFalse);
      final problemBefore = await _within(reader.getPublic('/api/v1/problems/Q-A'));
      expect(problemBefore['overallStatus'], 'pending_verification');

      final revised = await _within(author.reviseTopic(
        topicId: topicId,
        expectedVersion: returned['version'] as int,
        sourceMarkdown: '补充紧性假设后的修订稿。',
        intentId: 'app-revision-submit-01',
      ));
      expect(revised['state'], 'pending');
      final status = await _within(author.submissionStatus(
        kind: 'revision',
        intentId: 'app-revision-submit-01',
      ));
      expect(status['state'], 'pending');
      expect(status.containsKey('sourceMarkdown'), isFalse);

      final secondReviewer = CommunityApi(origin: origin);
      await _within(secondReviewer.login('s2@campus.example', 'fixture-password'));
      await _within(_authorizedPost(origin, secondReviewer.token!,
        '/api/v1/staff/topics/$topicId/decision', {
          'action': 'approve',
          'reason': '修订稿通过合成审核。',
          'expectedVersion': 3,
          'intentId': 'app-revision-approve-01',
        }));
      final publishedMine = await _within(author.getMyPosts());
      final published = (publishedMine['topics'] as List)
          .cast<Map<String, dynamic>>()
          .singleWhere((topic) => topic['topicId'] == topicId);
      expect(published['state'], 'published');
      expect(published['sourceMarkdown'], isNull);
      final problemAfter = await _within(reader.getPublic('/api/v1/problems/Q-A'));
      expect(problemAfter['overallStatus'], 'pending_verification');
    } catch (error) {
      final text = serverLog.toString();
      final tail = text.length <= 1200 ? text : text.substring(text.length - 1200);
      throw TestFailure('$error\n$tail');
    } finally {
      await Process.run('taskkill', ['/PID', '${process.pid}', '/T', '/F']);
      for (var attempt = 0; attempt < 10; attempt += 1) {
        try {
          if (db.existsSync()) db.deleteSync();
          break;
        } on FileSystemException {
          await Future<void>.delayed(const Duration(milliseconds: 100));
        }
      }
    }
  }, timeout: const Timeout(Duration(minutes: 2)));

  test('block stays personal and closure revokes both app sessions once', () async {
    final port = await _freePort();
    final origin = 'http://127.0.0.1:$port';
    final db = File('${Directory.systemTemp.path}/community-app-safety-$port.sqlite');
    if (db.existsSync()) db.deleteSync();
    final web = Directory('../../community-web').absolute.path;
    final process = await Process.start(
      'uv',
      ['run', 'uvicorn', 'site_app.main:app', '--host', '127.0.0.1', '--port', '$port'],
      workingDirectory: web,
      environment: {
        ...Platform.environment,
        'SITE_ENV': 'test',
        'DEMO_FIXTURES': '1',
        'COMMUNITY_DB': db.path,
        'SESSION_SECRET': 'isolation-secret-app',
        'PUBLIC_ORIGIN': origin,
      },
    );
    final serverLog = StringBuffer();
    process.stdout.listen((bytes) => serverLog.write(utf8.decode(bytes, allowMalformed: true)));
    process.stderr.listen((bytes) => serverLog.write(utf8.decode(bytes, allowMalformed: true)));
    try {
      await _within(_waitLive(origin));
      final reader = CommunityApi(origin: origin);
      await _within(reader.login('qiao.bei@outside.example', 'fixture-password'));
      final before = await _within(reader.getMine('/api/v1/me/feed'));
      expect(_topicIds(before), contains(102));
      await _within(reader.blockUser('lin-an'));
      final hidden = await _within(reader.getMine('/api/v1/me/feed'));
      expect(_topicIds(hidden), isNot(contains(102)));
      final publicFloor = await _within(reader.getPublic('/api/v1/discussions/102'));
      expect(publicFloor['topic'], isA<Map<String, dynamic>>());
      await _within(reader.unblockUser('lin-an'));
      expect(_topicIds(await _within(reader.getMine('/api/v1/me/feed'))), contains(102));
      final fresh = CommunityApi(origin: origin);
      await _within(fresh.register(
        email: 'app.fresh@outside.example',
        handle: 'app-fresh',
        nickname: '新读者',
        password: 'mailbox-pass',
      ));
      await _within(fresh.login('app.fresh@outside.example', 'mailbox-pass'));
      expect(_topicIds(await _within(fresh.getMine('/api/v1/me/feed'))), contains(102));

      const email = 'app.close@outside.example';
      const password = 'mailbox-pass';
      final registrar = CommunityApi(origin: origin);
      await _within(registrar.register(
        email: email,
        handle: 'app-close',
        nickname: '待注销',
        password: password,
      ));
      final deviceA = CommunityApi(origin: origin);
      final deviceB = CommunityApi(origin: origin);
      await _within(deviceA.login(email, password));
      await _within(deviceB.login(email, password));
      final previousUser = deviceA.user;
      final validB = deviceB.token;
      await expectLater(
        _within(deviceB.closeAccount(email: email, password: 'wrong-password',
          confirmation: '注销社区账号', intentId: 'app-close-wrong-password')),
        throwsA(isA<ApiException>().having((error) => error.status, 'status', 401)),
      );
      expect(deviceB.token, validB);
      expect((await _within(deviceB.getMine('/api/v1/me')))['handle'], 'app-close');
      final stale = deviceA.token;
      final loggedOut = await _within(deviceA.logout());
      expect(loggedOut['accountClosed'], false);
      deviceA.token = stale;
      deviceA.user = previousUser;
      try {
        await _within(deviceA.getMine('/api/v1/me'));
        fail('退出的设备不应再读到账号');
      } on ApiException catch (error) {
        expect(error.status, 401);
      }
      expect(deviceA.token, isNull);
      expect(deviceA.user, isNull);
      final stillThere = await _within(deviceB.getMine('/api/v1/me'));
      expect(stillThere['handle'], 'app-close');
      final secondToken = deviceB.token;
      final closed = await _within(deviceB.closeAccount(
        email: email,
        password: password,
        confirmation: '注销社区账号',
        intentId: 'app-close-intent-01',
      ));
      expect(closed['duplicate'], false);
      expect(closed['wechatUnbindOnly'], false);
      deviceB.token = secondToken;
      try {
        await _within(deviceB.getMine('/api/v1/me'));
        fail('另一台设备的登录也应失效');
      } on ApiException catch (error) {
        expect(error.status, 401);
      }
      final again = await _within(CommunityApi(origin: origin).closeAccount(
        email: email,
        password: password,
        confirmation: '注销社区账号',
        intentId: 'app-close-intent-02',
      ));
      expect(again['closureId'], closed['closureId']);
      expect(again['duplicate'], true);
      expect((await _within(reader.getMine('/api/v1/me')))['handle'], 'qiao-bei');
      try {
        await _within(CommunityApi(origin: origin).login(email, password));
        fail('注销后的账号不应再登录');
      } on ApiException catch (error) {
        expect(error.status, 403);
      }
    } catch (error) {
      final text = serverLog.toString();
      final tail = text.length <= 1200 ? text : text.substring(text.length - 1200);
      throw TestFailure('$error\n$tail');
    } finally {
      await Process.run('taskkill', ['/PID', '${process.pid}', '/T', '/F']);
      for (var attempt = 0; attempt < 10; attempt += 1) {
        try {
          if (db.existsSync()) db.deleteSync();
          break;
        } on FileSystemException {
          await Future<void>.delayed(const Duration(milliseconds: 100));
        }
      }
    }
  }, timeout: const Timeout(Duration(minutes: 2)));
}

List<int> _topicIds(Map<String, dynamic> feed) {
  return (feed['items'] as List).map((item) => (item as Map<String, dynamic>)['id'] as int).toList();
}

Future<Map<String, dynamic>> _authorizedPost(
  String origin,
  String token,
  String path,
  Map<String, dynamic> body,
) async {
  final client = HttpClient();
  try {
    final request = await client.postUrl(Uri.parse('$origin$path'));
    request.headers.set(HttpHeaders.acceptHeader, 'application/json');
    request.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
    request.headers.contentType = ContentType.json;
    request.write(jsonEncode(body));
    final response = await request.close();
    final text = await utf8.decodeStream(response);
    final result = jsonDecode(text) as Map<String, dynamic>;
    if (response.statusCode >= 400) {
      throw ApiException(response.statusCode, result.toString());
    }
    return result;
  } finally {
    client.close();
  }
}

Future<T> _within<T>(Future<T> future) {
  return future.timeout(const Duration(seconds: 8));
}

Future<int> _freePort() async {
  final socket = await ServerSocket.bind(InternetAddress.loopbackIPv4, 0);
  final port = socket.port;
  await socket.close();
  return port;
}

Future<void> _waitLive(String origin) async {
  for (var attempt = 0; attempt < 40; attempt += 1) {
    try {
      final health = await CommunityApi(origin: origin).getPublic('/health/live');
      if (health['status'] == 'live') return;
    } on Object {
      // 站点还在启动。
    }
    await Future<void>.delayed(const Duration(milliseconds: 200));
  }
  throw StateError('隔离站点没有启动');
}
