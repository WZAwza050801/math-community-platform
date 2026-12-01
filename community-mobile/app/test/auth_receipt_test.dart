import 'dart:async';

import 'package:community_app/community_api.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('invalid login receipts preserve the existing account', () async {
    final invalid = <Map<String, dynamic>>[
      {},
      {'token': '', 'user': {'forumUserId': 'b'}},
      {'token': 'new', 'user': null},
      {'token': 'new', 'user': {'forumUserId': ''}},
      {'token': 'new', 'user': {'forumUserId': 'b', 'researchAreas': 'not a list'}},
    ];
    for (final receipt in invalid) {
      final api = CommunityApi(origin: 'http://localhost', send: (_, _, _, _) async => receipt)
        ..token = 'old-token'
        ..user = {'forumUserId': 'a'};
      await expectLater(api.login('b', 'password'), throwsA(isA<ApiException>()));
      expect(api.token, 'old-token');
      expect(api.user!['forumUserId'], 'a');
    }
  });

  test('logout requires an explicit server receipt before clearing the account', () async {
    for (final receipt in <Map<String, dynamic>>[{}, {'ok': false}, {'ok': true}, {'accountClosed': false}]) {
      final api = CommunityApi(origin: 'http://localhost', send: (_, _, _, _) async => receipt)
        ..token = 'old-token'
        ..user = {'forumUserId': 'a'};
      await expectLater(api.logout(), throwsA(isA<ApiException>().having((e) => e.message, 'message', contains('尚未确认'))));
      expect(api.token, 'old-token');
      expect(api.user!['forumUserId'], 'a');
    }
  });

  test('a delayed logout receipt does not remove the newer account', () async {
    final pending = Completer<Map<String, dynamic>>();
    final api = CommunityApi(origin: 'http://localhost', send: (_, path, _, _) async {
      if (path.endsWith('/logout')) return pending.future;
      return {'token': 'new-token', 'user': {'forumUserId': 'b'}};
    })..token = 'old-token'..user = {'forumUserId': 'a'};
    final logout = api.logout();
    await api.login('b', 'password');
    pending.complete({'ok': true, 'accountClosed': false});
    await logout;
    expect(api.token, 'new-token');
    expect(api.user!['forumUserId'], 'b');
  });
}
