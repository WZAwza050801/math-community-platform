import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:path_provider/path_provider.dart';

class ReportClearResult {
  const ReportClearResult({required this.removed, required this.unidentifiable});
  final int removed;
  final int unidentifiable;
}

/// Private, account-scoped unsent drafts and pending reports. Never stores authentication tokens.
class ReportStore {
  ReportStore({Future<Directory> Function()? directory})
      : _directory = directory ?? getApplicationSupportDirectory,
        _unsent = ReplyDraftStore(directory: directory);

  final Future<Directory> Function() _directory;
  final ReplyDraftStore _unsent;
  static final Map<String, Future<void>> _locks = {};

  Future<T> _locked<T>(String origin, String owner, Future<T> Function() operation) async {
    final key = jsonEncode([origin, owner]);
    final previous = _locks[key] ?? Future<void>.value();
    final done = Completer<void>();
    _locks[key] = done.future;
    await previous;
    try {
      return await operation();
    } finally {
      done.complete();
      if (identical(_locks[key], done.future)) _locks.remove(key);
    }
  }

  Future<File> _file(String origin, String owner, int topicId, int postNumber) async {
    final base = await _directory();
    final folder = Directory('${base.path}${Platform.pathSeparator}pending-reports');
    await folder.create(recursive: true);
    final key = sha256.convert(utf8.encode(jsonEncode([origin, owner, topicId, postNumber])));
    return File('${folder.path}${Platform.pathSeparator}$key.json');
  }

  Future<Map<String, dynamic>?> load(String origin, String owner, int topicId, int postNumber) =>
      _locked(origin, owner, () async => _read(await _file(origin, owner, topicId, postNumber), topicId, postNumber));

  Future<Map<String, dynamic>?> _read(File file, int topicId, int postNumber) async {
    if (!await file.exists()) return null;
    final decoded = jsonDecode(await file.readAsString());
    if (decoded is! Map<String, dynamic> ||
        decoded['intentId'] is! String || (decoded['intentId'] as String).isEmpty ||
        !{'abuse', 'spam', 'unverified-batch'}.contains(decoded['ruleCode']) ||
        decoded['note'] is! String || (decoded['note'] as String).trim().isEmpty ||
        decoded['topicId'] != topicId || decoded['postNumber'] != postNumber) {
      throw const FormatException('待确认举报记录无效');
    }
    return decoded;
  }

  Future<void> save(String origin, String owner, int topicId, int postNumber, Map<String, dynamic> body) =>
      _locked(origin, owner, () async {
      final file = await _file(origin, owner, topicId, postNumber);
      await file.create(exclusive: true);
      await file.writeAsString(jsonEncode(body), flush: true);
    });

  Future<String?> fingerprint(String origin, String owner, int topicId, int postNumber) =>
      _locked(origin, owner, () async => _fingerprint(await _file(origin, owner, topicId, postNumber)));

  Future<String?> _fingerprint(File file) async {
    if (!await file.exists()) return null;
    return sha256.convert(await file.readAsBytes()).toString();
  }

  Future<bool> discardIfFingerprint(String origin, String owner, int topicId, int postNumber, String expected) =>
      _locked(origin, owner, () async {
      final file = await _file(origin, owner, topicId, postNumber);
      if (await _fingerprint(file) != expected) return false;
      await file.delete();
      return true;
    });

  Future<void> clearIfMatches(String origin, String owner, int topicId, int postNumber, String intentId) =>
      _locked(origin, owner, () async {
      final file = await _file(origin, owner, topicId, postNumber);
      final saved = await _read(file, topicId, postNumber);
      if (saved?['intentId'] == intentId) await file.delete();
    });

  String _unsentOrigin(String origin) => 'report-draft-v1:$origin';

  Future<ReplyDraftSnapshot> loadUnsent(String origin, String owner, int topicId, int postNumber) =>
      _locked(origin, owner, () async {
        final snapshot = await _unsent.load(_unsentOrigin(origin), owner, topicId, postNumber);
        final data = snapshot.data;
        if (data == null) return snapshot;
        if (data['pending'] != false || data['submitted'] != false ||
            !{'', 'abuse', 'spam', 'unverified-batch'}.contains(data['excerpt'])) {
          throw const FormatException('未提交举报草稿无效');
        }
        return ReplyDraftSnapshot({
          'note': data['body'],
          'ruleCode': data['excerpt'] == '' ? null : data['excerpt'],
          'intentId': data['intent'],
        }, snapshot.revision);
      });

  Future<String> saveUnsent(String origin, String owner, int topicId, int postNumber,
      {required String? rule, required String note, required String intentId, required Future<String?> expected}) =>
      _locked(origin, owner, () async {
        if (rule != null && !{'abuse', 'spam', 'unverified-batch'}.contains(rule)) {
          throw const FormatException('举报原因无效');
        }
        return _unsent.save(_unsentOrigin(origin), owner, topicId, postNumber, {
          'body': note, 'excerpt': rule ?? '', 'intent': intentId, 'pending': false, 'submitted': false,
        }, expected: expected);
      });

  Future<bool> discardUnsent(String origin, String owner, int topicId, int postNumber,
      {required Future<String?> expected}) =>
      _locked(origin, owner, () => _unsent.discard(_unsentOrigin(origin), owner, topicId, postNumber, expected: expected));

  /// A damaged legacy file cannot be attributed and must not be guessed at.
  Future<ReportClearResult> clearAccount(String origin, String owner) => _locked(origin, owner, () async {
    final base = await _directory();
    final folder = Directory('${base.path}${Platform.pathSeparator}pending-reports');
    var removed = 0;
    var unidentifiable = 0;
    final filename = RegExp(r'^[0-9a-f]{64}\.json$');
    if (await folder.exists()) {
      await for (final entry in folder.list(followLinks: false)) {
        final name = entry.path.split(Platform.pathSeparator).last;
        if (entry is! File || !filename.hasMatch(name)) continue;
        Object? decoded;
        try {
          decoded = jsonDecode(await entry.readAsString());
        } on FormatException {
          unidentifiable++;
          continue;
        }
        if (decoded is! Map || decoded['topicId'] is! int || decoded['postNumber'] is! int) {
          unidentifiable++;
          continue;
        }
        final expected = sha256.convert(utf8.encode(jsonEncode([origin, owner, decoded['topicId'], decoded['postNumber']])));
        if (name != '$expected.json') continue;
        await entry.delete();
        removed++;
      }
    }
    await _unsent.clearAccount(_unsentOrigin(origin), owner);
    return ReportClearResult(removed: removed, unidentifiable: unidentifiable);
  });
}
