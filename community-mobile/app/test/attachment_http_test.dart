import 'dart:io';
import 'dart:typed_data';

import 'package:community_app/community_api.dart';
import 'package:community_app/attachments.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('untrusted metadata cannot supply an external or mismatched attachment path', () {
    final items = publicAttachments([
      {'id': 'safe', 'name': '示例.png', 'mediaType': 'image/png', 'size': 10,
        'contentPath': '/api/v1/attachments/safe/content'},
      {'id': 'safe', 'name': '重复.png', 'mediaType': 'image/png', 'size': 10,
        'contentPath': '/api/v1/attachments/safe/content'},
      {'id': 'remote', 'name': '外部.pdf', 'mediaType': 'application/pdf', 'size': 10,
        'contentPath': 'https://example.org/remote.pdf'},
      {'id': 'wrong', 'name': '错位.pdf', 'mediaType': 'application/pdf', 'size': 10,
        'contentPath': '/api/v1/attachments/other/content'},
      {'id': 'large', 'name': '大图.png', 'mediaType': 'image/png', 'size': 2097153,
        'contentPath': '/api/v1/attachments/large/content'},
    ]);
    expect(items.map((item) => item.id), ['safe']);
    expect(publicAttachments(null), isEmpty);
  });

  test('public attachment download validates status, type, size, signature and redirects', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    final authorization = <String?>[];
    var redirected = 0;
    server.listen((request) async {
      authorization.add(request.headers.value(HttpHeaders.authorizationHeader));
      final path = request.uri.path;
      if (path.contains('/redirect/')) {
        request.response.statusCode = 302;
        request.response.headers.set(HttpHeaders.locationHeader, '/api/v1/attachments/followed/content');
      } else if (path.contains('/private/')) {
        request.response.statusCode = 404;
      } else {
        if (path.contains('/followed/')) redirected++;
        request.response.headers.contentType = ContentType(path.contains('/wrongtype/') ? 'text' : 'image', path.contains('/wrongtype/') ? 'html' : 'png');
        if (path.contains('/big/')) {
          request.response.add(Uint8List(2097153));
        } else if (path.contains('/badsig/')) {
          request.response.add([0, 1, 2, 3, 4, 5, 6, 7]);
        } else {
          request.response.add([137, 80, 78, 71, 13, 10, 26, 10]);
        }
      }
      await request.response.close();
    });
    final api = CommunityApi(origin: 'http://127.0.0.1:${server.port}')..token = 'not-for-public-files';
    String path(String id) => '/api/v1/attachments/$id/content';
    try {
      expect(await api.getPublicAttachment(path('good'), 'image/png'), [137, 80, 78, 71, 13, 10, 26, 10]);
      for (final id in ['redirect', 'private', 'wrongtype', 'big', 'badsig']) {
        await expectLater(api.getPublicAttachment(path(id), 'image/png'), throwsA(isA<ApiException>()));
      }
      await expectLater(api.getPublicAttachment('https://example.org/private', 'image/png'), throwsA(isA<ApiException>()));
      expect(authorization.every((header) => header == null), isTrue);
      expect(redirected, 0);
    } finally {
      await server.close(force: true);
    }
  });
}
