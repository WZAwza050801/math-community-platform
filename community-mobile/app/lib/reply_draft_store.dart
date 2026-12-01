import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:path_provider/path_provider.dart';

class ReplyDraftConflict implements Exception {
  const ReplyDraftConflict();
  @override
  String toString() => '回复草稿已被其他页面修改';
}

class ReplyDraftSnapshot {
  const ReplyDraftSnapshot(this.data, this.revision);
  final Map<String, dynamic>? data;
  final String? revision;
}

/// Local drafts; contains no authentication tokens. Locks cover this isolate only.
class ReplyDraftStore {
  ReplyDraftStore({Future<Directory> Function()? directory})
      : _directory = directory ?? getApplicationSupportDirectory;

  final Future<Directory> Function() _directory;
  static final Map<String, Future<void>> _locks = {};
  static final RegExp _fileName = RegExp(r'^[0-9a-f]{64}\.[0-9]{20}\.json$');
  static final RegExp _tempName = RegExp(r'^[0-9a-f]{64}\.[0-9]{20}\.tmp$');

  String _hash(Object value) => sha256.convert(utf8.encode(jsonEncode(value))).toString();

  Future<T> _enqueue<T>(String origin, String owner, Future<T> Function() operation) {
    final key = _hash([origin, owner]);
    final previous = _locks[key] ?? Future<void>.value();
    final done = Completer<void>();
    _locks[key] = done.future;
    return () async {
      await previous;
      try {
        return await operation();
      } finally {
        done.complete();
        if (identical(_locks[key], done.future)) _locks.remove(key);
      }
    }();
  }

  Future<Directory> _account(String origin, String owner) async {
    final base = await _directory();
    return Directory('${base.path}${Platform.pathSeparator}reply-drafts${Platform.pathSeparator}${_hash([origin, owner])}');
  }

  Future<List<File>> _versions(Directory dir, int topicId, int postNumber) async {
    if (!await dir.exists()) return [];
    final prefix = '${_hash([topicId, postNumber])}.';
    final files = <File>[];
    await for (final entry in dir.list(followLinks: false)) {
      final name = entry.path.split(Platform.pathSeparator).last;
      if (entry is File && name.startsWith(prefix) && _fileName.hasMatch(name)) files.add(entry);
    }
    files.sort((a, b) => a.path.compareTo(b.path));
    return files;
  }

  Future<ReplyDraftSnapshot> _read(List<File> versions) async {
    if (versions.isEmpty) return const ReplyDraftSnapshot(null, null);
    final bytes = await versions.last.readAsBytes();
    final revision = sha256.convert(bytes).toString();
    final value = jsonDecode(utf8.decode(bytes));
    if (value is! Map<String, dynamic> || value['generation'] is! int || !value.containsKey('data')) {
      throw const FormatException('回复草稿记录无效');
    }
    final data = value['data'];
    if (data != null && !_valid(data)) throw const FormatException('回复草稿记录无效');
    return ReplyDraftSnapshot(data == null ? null : Map<String, dynamic>.from(data as Map), revision);
  }

  bool _valid(Object? data) => data is Map<String, dynamic> &&
      (data.length == 5 || (data.length == 6 && data.containsKey('attachmentId'))) &&
      (!data.containsKey('attachmentId') || (data['attachmentId'] is String &&
        ((data['attachmentId'] as String).isEmpty || RegExp(r'^img-[0-9a-f]{32}$').hasMatch(data['attachmentId'] as String)))) &&
      data['body'] is String && data['excerpt'] is String &&
      data['intent'] is String && (data['intent'] as String).isNotEmpty &&
      data['pending'] is bool && data['submitted'] is bool &&
      !(data['pending'] == true && data['submitted'] == true);

  Future<ReplyDraftSnapshot> load(String origin, String owner, int topicId, int postNumber) =>
      _enqueue(origin, owner, () async => _read(await _versions(await _account(origin, owner), topicId, postNumber)));

  /// Raw fingerprint can be obtained even when the latest record is damaged.
  Future<String?> fingerprint(String origin, String owner, int topicId, int postNumber) =>
      _enqueue(origin, owner, () async {
        final files = await _versions(await _account(origin, owner), topicId, postNumber);
        return files.isEmpty ? null : sha256.convert(await files.last.readAsBytes()).toString();
      });

  Future<String> save(String origin, String owner, int topicId, int postNumber,
      Map<String, dynamic> data, {required Future<String?> expected}) {
    final copy = Map<String, dynamic>.from(data);
    return _enqueue(origin, owner, () async {
      if (!_valid(copy)) throw const FormatException('回复草稿字段无效');
      final dir = await _account(origin, owner);
      final files = await _versions(dir, topicId, postNumber);
      final current = await _read(files);
      if (current.revision != await expected) throw const ReplyDraftConflict();
      return _write(dir, files, topicId, postNumber, copy);
    });
  }

  Future<String> _write(Directory dir, List<File> files, int topicId, int postNumber,
      Map<String, dynamic>? data) async {
    await dir.create(recursive: true);
    final last = files.isEmpty ? 0 : int.parse(files.last.path.split('.').reversed.elementAt(1));
    final generation = last + 1;
    final prefix = '${_hash([topicId, postNumber])}.${generation.toString().padLeft(20, '0')}';
    final temporary = File('${dir.path}${Platform.pathSeparator}$prefix.tmp');
    final target = File('${dir.path}${Platform.pathSeparator}$prefix.json');
    final bytes = utf8.encode(jsonEncode({'generation': generation, 'data': data}));
    await temporary.writeAsBytes(bytes, flush: true);
    await temporary.rename(target.path);
    for (final old in files) {
      try { await old.delete(); } on FileSystemException { /* committed; cleanup may be retried later */ }
    }
    return sha256.convert(bytes).toString();
  }

  Future<bool> discard(String origin, String owner, int topicId, int postNumber,
      {required Future<String?> expected}) => _enqueue(origin, owner, () async {
    final dir = await _account(origin, owner);
    final files = await _versions(dir, topicId, postNumber);
    final current = files.isEmpty ? null : sha256.convert(await files.last.readAsBytes()).toString();
    if (current != await expected) return false;
    await _write(dir, files, topicId, postNumber, null);
    return true;
  });

  Future<void> clearAccount(String origin, String owner) => _enqueue(origin, owner, () async {
    final dir = await _account(origin, owner);
    if (!await dir.exists()) return;
    await for (final entry in dir.list(followLinks: false)) {
      final name = entry.path.split(Platform.pathSeparator).last;
      if (entry is! File || (!_fileName.hasMatch(name) && !_tempName.hasMatch(name))) {
        throw FileSystemException('回复草稿目录包含未知文件，未清理', entry.path);
      }
      await entry.delete();
    }
    await dir.delete();
  });
}
