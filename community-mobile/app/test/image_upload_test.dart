import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:community_app/community_api.dart';
import 'package:flutter_test/flutter_test.dart';

const imageId = 'img-0123456789abcdef0123456789abcdef';
final png = Uint8List.fromList([137, 80, 78, 71, 13, 10, 26, 10, 1, 2, 3]);

void main() {
  test('uploads PNG with the current bearer and adds its id to the same reply', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(() => server.close(force: true));
    final captured = <Map<String, dynamic>>[];
    server.listen((request) async {
      final bytes = await request.fold<List<int>>([], (all, part) => all..addAll(part));
      captured.add({'path': request.uri.path, 'method': request.method,
        'auth': request.headers.value('authorization'), 'type': request.headers.contentType?.mimeType, 'body': bytes});
      request.response.headers.contentType = ContentType.json;
      request.response.write(jsonEncode(request.uri.path.contains('attachment-drafts')
        ? {'attachmentId': imageId, 'expiresAt': '2099-01-01T00:00:00Z'}
        : {'topicId': 102, 'postNumber': 12, 'state': 'published'}));
      await request.response.close();
    });
    final api = CommunityApi(origin: 'http://127.0.0.1:${server.port}');
    api.token = 'account-a';
    final staged = await api.stageReplyImage(bytes: png, intentId: 'test-image-intent', tokenSnapshot: 'account-a');
    expect(staged['attachmentId'], imageId);
    await api.quoteFloor(topicId: 102, postNumber: 3, excerpt: '原楼', sourceMarkdown: '图片回复',
      intentId: 'reply-intent-01', attachmentId: imageId);
    expect(captured[0]['path'], '/api/v1/me/attachment-drafts/test-image-intent');
    expect(captured[0]['auth'], 'Bearer account-a');
    expect(captured[0]['type'], 'image/png');
    expect(captured[0]['body'], png);
    final payload = jsonDecode(utf8.decode(captured[1]['body'] as List<int>)) as Map;
    expect(payload['attachmentIds'], [imageId]);
    expect(payload['quoteRef']['postNumber'], 3);
  });

  test('rejects wrong account, unsafe ids and invalid bytes before sending', () async {
    var sends = 0;
    final api = CommunityApi(origin: 'http://127.0.0.1', stageImage: (intent, bytes, token) async {
      sends++;
      return {'attachmentId': imageId, 'expiresAt': '2099-01-01T00:00:00Z'};
    });
    api.token = 'new-account';
    await expectLater(api.stageReplyImage(bytes: png, intentId: 'test-image-intent', tokenSnapshot: 'old-account'), throwsA(isA<ApiException>()));
    await expectLater(api.stageReplyImage(bytes: Uint8List(9), intentId: 'test-image-intent', tokenSnapshot: 'new-account'), throwsA(isA<ApiException>()));
    await expectLater(api.stageReplyImage(bytes: png, intentId: '../bad', tokenSnapshot: 'new-account'), throwsA(isA<ApiException>()));
    await expectLater(api.stageReplyImage(bytes: Uint8List(2097153), intentId: 'test-image-intent', tokenSnapshot: 'new-account'), throwsA(isA<ApiException>()));
    expect(sends, 0);
  });

  test('an old upload 401 does not clear a newer signed-in account', () async {
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://127.0.0.1', stageImage: (_, _, _) => pending.future);
    api.token = 'account-a';
    api.user = {'forumUserId': 'a'};
    final request = api.stageReplyImage(bytes: png, intentId: 'test-image-intent', tokenSnapshot: 'account-a');
    api.token = 'account-b';
    api.user = {'forumUserId': 'b'};
    pending.completeError(ApiException(401, 'expired'));
    await expectLater(request, throwsA(isA<ApiException>()));
    expect(api.token, 'account-b');
    expect(api.user!['forumUserId'], 'b');
  });

  test('current upload 401 clears only the expired session', () async {
    final api = CommunityApi(origin: 'http://127.0.0.1', stageImage: (_, _, _) async {
      throw ApiException(401, 'expired');
    });
    api.token = 'account-a';
    api.user = {'forumUserId': 'a'};
    await expectLater(api.stageReplyImage(bytes: png, intentId: 'test-image-intent', tokenSnapshot: 'account-a'),
      throwsA(isA<ApiException>()));
    expect(api.token, isNull);
    expect(api.user, isNull);
    expect(api.sessionInvalidations.value, 1);
  });

  test('image upload never forwards the bearer token through a redirect', () async {
    final destination = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(() async { await server.close(force: true); await destination.close(force: true); });
    var destinationRequests = 0;
    destination.listen((request) async { destinationRequests++; await request.response.close(); });
    server.listen((request) async {
      await request.drain();
      request.response.statusCode = 302;
      request.response.headers.set('location', 'http://127.0.0.1:${destination.port}/unexpected');
      request.response.write('{}');
      await request.response.close();
    });
    final api = CommunityApi(origin: 'http://127.0.0.1:${server.port}')..token = 'synthetic-token';
    await expectLater(api.stageReplyImage(bytes: png, intentId: 'test-image-intent', tokenSnapshot: 'synthetic-token'),
      throwsA(isA<ApiException>()));
    expect(destinationRequests, 0);
  });
}
