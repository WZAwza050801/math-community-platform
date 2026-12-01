import 'dart:async';
import 'dart:io';

import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final draft = <String, dynamic>{
    'body': '数学回复', 'excerpt': '原楼', 'intent': 'intent-a',
    'pending': true, 'submitted': false,
  };

  test('reopens and isolates drafts; compare-and-swap prevents stale changes', () async {
    final dir = await Directory.systemTemp.createTemp('reply-draft-test-');
    addTearDown(() => dir.delete(recursive: true));
    final a = ReplyDraftStore(directory: () async => dir);
    final b = ReplyDraftStore(directory: () async => dir);
    final version = await a.save('one', 'user', 102, 3, draft, expected: Future.value(null));
    final reopened = await b.load('one', 'user', 102, 3);
    expect(reopened.data, draft);
    expect(reopened.revision, version);
    expect((await b.load('two', 'user', 102, 3)).data, isNull);
    expect((await b.load('one', 'other', 102, 3)).data, isNull);
    expect((await b.load('one', 'user', 102, 4)).data, isNull);
    final next = await b.save('one', 'user', 102, 3, {...draft, 'body': '修改'}, expected: Future.value(version));
    await expectLater(a.save('one', 'user', 102, 3, draft, expected: Future.value(version)), throwsA(isA<ReplyDraftConflict>()));
    expect(await a.discard('one', 'user', 102, 3, expected: Future.value(version)), false);
    expect(await a.discard('one', 'user', 102, 3, expected: Future.value(next)), true);
    expect((await a.load('one', 'user', 102, 3)).data, isNull);
    await expectLater(a.save('one', 'user', 102, 3, draft, expected: Future.value(null)), throwsA(isA<ReplyDraftConflict>()));
  });

  test('calls queue synchronously before asynchronous directory lookup', () async {
    final dir = await Directory.systemTemp.createTemp('reply-draft-queue-');
    addTearDown(() => dir.delete(recursive: true));
    final wait = Completer<Directory>();
    final a = ReplyDraftStore(directory: () => wait.future);
    final b = ReplyDraftStore(directory: () async => dir);
    final first = a.save('one', 'user', 102, 3, draft, expected: Future.value(null));
    final second = a.save('one', 'user', 102, 3, {...draft, 'body': '第二次'}, expected: first);
    final read = b.load('one', 'user', 102, 3);
    wait.complete(dir);
    final version = await second;
    expect((await read).data!['body'], '第二次');
    expect((await read).revision, version);
  });

  test('image identifier survives restart and remains isolated by account and server', () async {
    final dir = await Directory.systemTemp.createTemp('reply-image-draft-');
    addTearDown(() => dir.delete(recursive: true));
    final store = ReplyDraftStore(directory: () async => dir);
    const imageId = 'img-0123456789abcdef0123456789abcdef';
    final withImage = {...draft, 'attachmentId': imageId};
    await store.save('one', 'a', 102, 3, withImage, expected: Future.value(null));
    final reopened = ReplyDraftStore(directory: () async => dir);
    expect((await reopened.load('one', 'a', 102, 3)).data, withImage);
    expect((await reopened.load('one', 'b', 102, 3)).data, isNull);
    expect((await reopened.load('two', 'a', 102, 3)).data, isNull);
    await expectLater(store.save('one', 'c', 102, 3, {...draft, 'attachmentId': '../secret'},
      expected: Future.value(null)), throwsFormatException);
  });

  test('corruption is preserved until fingerprint-confirmed discard', () async {
    final dir = await Directory.systemTemp.createTemp('reply-draft-corrupt-');
    addTearDown(() => dir.delete(recursive: true));
    final store = ReplyDraftStore(directory: () async => dir);
    await store.save('one', 'user', 102, 3, draft, expected: Future.value(null));
    final files = await dir.list(recursive: true).where((entry) => entry is File).toList();
    final file = files.single as File;
    await file.writeAsString('{broken');
    await expectLater(store.load('one', 'user', 102, 3), throwsFormatException);
    final fingerprint = await store.fingerprint('one', 'user', 102, 3);
    await expectLater(store.save('one', 'user', 102, 3, draft, expected: Future.value(fingerprint)), throwsFormatException);
    expect(await store.discard('one', 'user', 102, 3, expected: Future.value('old')), false);
    expect(await store.discard('one', 'user', 102, 3, expected: Future.value(fingerprint)), true);
    expect((await store.load('one', 'user', 102, 3)).data, isNull);
  });

  test('account clear preserves other users and services; failed storage propagates', () async {
    final dir = await Directory.systemTemp.createTemp('reply-draft-clear-');
    addTearDown(() => dir.delete(recursive: true));
    final store = ReplyDraftStore(directory: () async => dir);
    await store.save('one', 'a', 102, 3, draft, expected: Future.value(null));
    await store.save('one', 'a', 102, 4, draft, expected: Future.value(null));
    await store.save('one', 'b', 102, 3, draft, expected: Future.value(null));
    await store.save('two', 'a', 102, 3, draft, expected: Future.value(null));
    await store.clearAccount('one', 'a');
    expect((await store.load('one', 'a', 102, 3)).data, isNull);
    expect((await store.load('one', 'a', 102, 4)).data, isNull);
    expect((await store.load('one', 'b', 102, 3)).data, draft);
    expect((await store.load('two', 'a', 102, 3)).data, draft);
    final bad = ReplyDraftStore(directory: () => Future.error(const FileSystemException('disk error')));
    await expectLater(bad.save('one', 'a', 102, 3, draft, expected: Future.value(null)), throwsA(isA<FileSystemException>()));
  });
}
