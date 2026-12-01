import 'dart:io';

import 'package:community_app/account_draft_store.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter_test/flutter_test.dart';

void cleanup(Directory dir) {
  final path = Directory(dir.resolveSymbolicLinksSync());
  final temp = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
  if (path.parent.path != temp.path || !path.path.split(Platform.pathSeparator).last.startsWith('account-draft-')) {
    throw StateError('Unexpected temporary test directory');
  }
  path.deleteSync(recursive: true);
}

void main() {
  test('correction drafts are isolated by account and retain request target', () async {
    final dir = await Directory.systemTemp.createTemp('account-draft-correction-');
    addTearDown(() => cleanup(dir));
    final store = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    final correction = {'topicId': 102, 'postNumber': 3, 'version': 2, 'body': '原文修订',
      'reason': '补充假设', 'intent': 'correction-draft-01', 'pending': true, 'submitted': false};
    await store.save('https://a', 'user-a', 'correction', correction, expected: Future.value(null));
    expect((await store.load('https://a', 'user-a', 'correction')).data, correction);
    expect((await store.load('https://a', 'user-b', 'correction')).data, isNull);
    expect((await store.load('https://b', 'user-a', 'correction')).data, isNull);
    await expectLater(store.save('https://a', 'user-a', 'correction', {...correction, 'postNumber': 0},
      expected: Future.value(null)), throwsFormatException);
  });
  test('new instances recover separate account, service and draft slots', () async {
    final dir = await Directory.systemTemp.createTemp('account-draft-test-');
    addTearDown(() => cleanup(dir));
    final first = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    final proof = {'title': '证明', 'body': '正文', 'intent': 'p1', 'pending': true, 'submitted': false};
    final revision = {'topicId': 17, 'version': 2, 'body': '修订', 'intent': 'r1', 'pending': false, 'submitted': false};
    await first.save('https://a', 'user-a', 'proof', proof, expected: Future.value(null));
    await first.save('https://a', 'user-a', 'revision', revision, expected: Future.value(null));
    final reopened = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    expect((await reopened.load('https://a', 'user-a', 'proof')).data, proof);
    expect((await reopened.load('https://a', 'user-a', 'revision')).data, revision);
    expect((await reopened.load('https://b', 'user-a', 'proof')).data, isNull);
    expect((await reopened.load('https://a', 'user-b', 'proof')).data, isNull);
    await reopened.clearAccount('https://a', 'user-a');
    expect((await reopened.load('https://a', 'user-a', 'proof')).data, isNull);
    expect((await reopened.load('https://a', 'user-a', 'revision')).data, isNull);
  });

  test('chained writes queue and stale version cannot overwrite newer text', () async {
    final dir = await Directory.systemTemp.createTemp('account-draft-queue-');
    addTearDown(() => cleanup(dir));
    final store = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    Map<String, dynamic> proof(String text) => {'title': text, 'body': '正文', 'intent': 'p1', 'pending': false, 'submitted': false};
    final one = store.save('https://a', 'u', 'proof', proof('一'), expected: Future.value(null));
    final two = store.save('https://a', 'u', 'proof', proof('二'), expected: one);
    final load = store.load('https://a', 'u', 'proof');
    await two;
    expect((await load).data!['title'], '二');
    await expectLater(store.save('https://a', 'u', 'proof', proof('旧'), expected: one), throwsA(isA<ReplyDraftConflict>()));
    expect((await store.load('https://a', 'u', 'proof')).data!['title'], '二');
  });

  test('nested corrupt payload cannot be overwritten until fingerprint confirmation', () async {
    final dir = await Directory.systemTemp.createTemp('account-draft-damaged-');
    addTearDown(() => cleanup(dir));
    final backing = ReplyDraftStore(directory: () async => dir);
    final store = AccountDraftStore(backing);
    await backing.save('https://a', 'u', -1, 0, {
      'body': '{bad', 'excerpt': 'account-proof-v1', 'intent': 'p', 'pending': false, 'submitted': false,
    }, expected: Future.value(null));
    final fingerprint = await store.fingerprint('https://a', 'u', 'proof');
    await expectLater(store.load('https://a', 'u', 'proof'), throwsFormatException);
    await expectLater(store.save('https://a', 'u', 'proof', {
      'title': 'new', 'body': '', 'intent': 'new', 'pending': false, 'submitted': false,
    }, expected: Future.value(fingerprint)), throwsFormatException);
    expect(await store.discard('https://a', 'u', 'proof', expected: Future.value('wrong')), isFalse);
    expect(await store.discard('https://a', 'u', 'proof', expected: Future.value(fingerprint)), isTrue);
    expect((await store.load('https://a', 'u', 'proof')).data, isNull);
  });

  test('invalid data and inaccessible storage are rejected', () async {
    final dir = await Directory.systemTemp.createTemp('account-draft-fail-');
    addTearDown(() => cleanup(dir));
    final store = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    await expectLater(store.save('https://a', 'u', 'proof', {
      'title': '', 'body': '', 'intent': 'i', 'pending': true, 'submitted': true,
    }, expected: Future.value(null)), throwsFormatException);
    final failed = AccountDraftStore(ReplyDraftStore(directory: () => Future.error(FileSystemException('failed'))));
    await expectLater(failed.load('https://a', 'u', 'proof'), throwsA(isA<FileSystemException>()));
  });

  test('account clearing waits for already queued writes', () async {
    final dir = await Directory.systemTemp.createTemp('account-draft-clear-');
    addTearDown(() => cleanup(dir));
    final store = AccountDraftStore(ReplyDraftStore(directory: () async => dir));
    final write = store.save('https://a', 'u', 'proof', {
      'title': '排队中', 'body': '正文', 'intent': 'i', 'pending': false, 'submitted': false,
    }, expected: Future.value(null));
    final clear = store.clearAccount('https://a', 'u');
    await write;
    await clear;
    expect((await store.load('https://a', 'u', 'proof')).data, isNull);
  });
}
