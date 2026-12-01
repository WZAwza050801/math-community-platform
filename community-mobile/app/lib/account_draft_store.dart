import 'dart:async';
import 'dart:convert';

import 'package:community_app/reply_draft_store.dart';

/// Account draft slots share the reply store's account cleanup and isolation.
/// Negative topic ids are reserved for these private slots, never public floors.
class AccountDraftStore {
  AccountDraftStore(this.backing);
  final ReplyDraftStore backing;
  static final Map<String, Future<void>> _locks = {};

  int _slot(String kind) => switch (kind) {
    'proof' => -1,
    'revision' => -2,
    'correction' => -3,
    _ => throw ArgumentError.value(kind, 'kind'),
  };

  Future<T> _queue<T>(String origin, String owner, Future<T> Function() action) {
    final key = jsonEncode([origin, owner]);
    final previous = _locks[key] ?? Future<void>.value();
    final done = Completer<void>();
    _locks[key] = done.future;
    return () async {
      await previous;
      try {
        return await action();
      } finally {
        done.complete();
        if (identical(_locks[key], done.future)) _locks.remove(key);
      }
    }();
  }

  bool _valid(String kind, Map<String, dynamic> value) {
    final common = value['body'] is String && value['intent'] is String &&
        (value['intent'] as String).isNotEmpty && value['pending'] is bool &&
        value['submitted'] is bool && !(value['pending'] == true && value['submitted'] == true);
    if (!common) return false;
    return switch (kind) {
      'proof' => value['title'] is String &&
          (value.length == 5 || value.length == 6 && value['problemUid'] is String ||
           value.length == 7 && value['problemUid'] is String && value['topicKind'] is String),
      'revision' => value.length == 6 && value['topicId'] is int &&
          (value['topicId'] as int) > 0 && value['version'] is int && (value['version'] as int) > 0,
      'correction' => value.length == 8 && value['topicId'] is int && (value['topicId'] as int) > 0 &&
          value['postNumber'] is int && (value['postNumber'] as int) > 0 && value['version'] is int &&
          (value['version'] as int) > 0 && value['reason'] is String,
      _ => false,
    };
  }

  ReplyDraftSnapshot _decode(String kind, ReplyDraftSnapshot snapshot) {
    final record = snapshot.data;
    if (record == null) return snapshot;
    if (record['excerpt'] != 'account-$kind-v1') throw const FormatException('草稿类型无效');
    final decoded = jsonDecode(record['body'] as String);
    if (decoded is! Map<String, dynamic> || !_valid(kind, decoded) ||
        decoded['intent'] != record['intent'] || decoded['pending'] != record['pending'] ||
        decoded['submitted'] != record['submitted']) {
      throw const FormatException('草稿内容无效');
    }
    return ReplyDraftSnapshot(decoded, snapshot.revision);
  }

  Future<ReplyDraftSnapshot> load(String origin, String owner, String kind) {
    final slot = _slot(kind);
    return _queue(origin, owner, () async => _decode(kind, await backing.load(origin, owner, slot, 0)));
  }

  Future<String> save(String origin, String owner, String kind, Map<String, dynamic> data,
      {required Future<String?> expected}) {
    final slot = _slot(kind);
    final copy = Map<String, dynamic>.from(data);
    return _queue(origin, owner, () async {
      if (!_valid(kind, copy)) throw const FormatException('草稿字段无效');
      _decode(kind, await backing.load(origin, owner, slot, 0));
      return backing.save(origin, owner, slot, 0, {
        'body': jsonEncode(copy), 'excerpt': 'account-$kind-v1',
        'intent': copy['intent'], 'pending': copy['pending'], 'submitted': copy['submitted'],
      }, expected: expected);
    });
  }

  Future<String?> fingerprint(String origin, String owner, String kind) {
    final slot = _slot(kind);
    return _queue(origin, owner, () => backing.fingerprint(origin, owner, slot, 0));
  }

  Future<bool> discard(String origin, String owner, String kind, {required Future<String?> expected}) {
    final slot = _slot(kind);
    return _queue(origin, owner, () => backing.discard(origin, owner, slot, 0, expected: expected));
  }

  Future<void> clearAccount(String origin, String owner) =>
      _queue(origin, owner, () => backing.clearAccount(origin, owner));
}
