import 'package:community_app/community_api.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('correction request and recovery preserve target and intent', () async {
    final calls = <Map<String, dynamic>>[];
    final api = CommunityApi(origin: 'http://local', send: (method, path, json, token) async {
      calls.add({'method': method, 'path': path, 'json': json, 'token': token});
      return {'ok': true};
    })..token = 'fixture-token';
    await api.correctFloor(topicId: 102, postNumber: 3, expectedVersion: 2,
      sourceMarkdown: '正文', reason: '补充假设', intentId: 'correction-intent-01');
    await api.submissionStatus(kind: 'correction', intentId: 'correction-intent-01');
    expect(calls[0], {'method': 'POST', 'path': '/api/v1/discussions/102/posts/3/corrections',
      'json': {'sourceMarkdown': '正文', 'reason': '补充假设', 'expectedVersion': 2, 'intentId': 'correction-intent-01'},
      'token': 'fixture-token'});
    expect(calls[1]['path'], '/api/v1/me/submissions/correction/correction-intent-01');
  });
}
