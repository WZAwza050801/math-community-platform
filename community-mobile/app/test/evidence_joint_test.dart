import 'dart:convert';
import 'dart:io';

import 'package:community_app/community_api.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final origin = Platform.environment['COMMUNITY_ORIGIN'] ?? '';
  final basisId = Platform.environment['COMMUNITY_BASIS_EVENT_ID'] ?? '';
  final decisionId = Platform.environment['COMMUNITY_DECISION_EVENT_ID'] ?? '';

  test('Flutter reads and retracts the same synthetic overall evidence', () async {
    final api = CommunityApi(origin: origin);
    final login = await api.login('r@campus.example', 'fixture-password');
    final before = await api.getPublic('/api/v1/problems/Q-A');
    expect(before['overallStatus'], 'verified');
    final beforeEvent = (before['events'] as List).cast<Map<String, dynamic>>()
        .firstWhere((event) => event['id'] == decisionId);
    expect(beforeEvent['basisState'], 'valid');
    expect(beforeEvent['basisEventIds'], [basisId]);

    final http = HttpClient();
    try {
      final request = await http.postUrl(Uri.parse('$origin/api/v1/staff/problems/Q-A/events'));
      request.headers.contentType = ContentType.json;
      request.headers.set(HttpHeaders.authorizationHeader, 'Bearer ${login['token']}');
      request.write(jsonEncode({
        'eventType': 'retraction', 'verificationStatus': 'accepted', 'occurredOn': '2026-11-24',
        'datePrecision': 'day', 'scope': 'overall', 'statementRef': 'Q-A 原题',
        'sourceTitle': 'Flutter 联合验收撤回', 'sourceHref': '/sources/source-01',
        'supersedesId': basisId, 'intentId': 'joint-evidence-withdrawal',
      }));
      final response = await request.close();
      final body = await utf8.decoder.bind(response).join();
      expect(response.statusCode, 200, reason: body);
    } finally {
      http.close(force: true);
    }
    final after = await api.getPublic('/api/v1/problems/Q-A');
    expect(after['overallStatus'], 'pending_verification');
    final afterEvent = (after['events'] as List).cast<Map<String, dynamic>>()
        .firstWhere((event) => event['id'] == decisionId);
    expect(afterEvent['basisState'], 'unavailable');
    expect(afterEvent['basisEventIds'], [basisId]);
  }, skip: origin.isEmpty || basisId.isEmpty || decisionId.isEmpty
      ? 'Run via scripts/joint_acceptance.mjs with an isolated shared API.' : false,
    timeout: const Timeout(Duration(seconds: 30)));
}
