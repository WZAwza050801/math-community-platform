import 'dart:convert';
import 'dart:io';

import 'package:community_app/community_api.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('a stalled response body times out as an uncertain network error', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(() => server.close(force: true));
    server.listen((request) {
      request.response.headers.contentType = ContentType.json;
      request.response.write('{"unfinished":');
      request.response.flush();
    });
    final api = CommunityApi(origin: 'http://127.0.0.1:${server.port}', requestTimeout: const Duration(milliseconds: 250));
    await expectLater(api.getPublic('/hang'), throwsA(isA<ApiException>()
        .having((e) => e.status, 'status', 0)
        .having((e) => e.message, 'message', contains('超时'))));
  });

  test('connection failure and malformed JSON are reported as errors rather than unhandled exceptions', () async {
    final closedSocket = await ServerSocket.bind(InternetAddress.loopbackIPv4, 0);
    final closedPort = closedSocket.port;
    await closedSocket.close();
    final offline = CommunityApi(origin: 'http://127.0.0.1:$closedPort', requestTimeout: const Duration(seconds: 1));
    await expectLater(offline.getPublic('/offline'), throwsA(isA<ApiException>().having((e) => e.status, 'status', 0)));
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(() => server.close(force: true));
    server.listen((request) async {
      request.response.headers.contentType = ContentType.json;
      request.response.add(utf8.encode('{not-json'));
      await request.response.close();
    });
    final malformed = CommunityApi(origin: 'http://127.0.0.1:${server.port}');
    await expectLater(malformed.getPublic('/invalid'), throwsA(isA<ApiException>().having((e) => e.status, 'status', 0)));
  });
}
