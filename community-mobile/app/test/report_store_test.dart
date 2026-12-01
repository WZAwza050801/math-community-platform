import 'dart:io';
import 'dart:async';

import 'package:community_app/report_store.dart';
import 'package:flutter_test/flutter_test.dart';

void cleanupAddedDirectory(Directory dir) {
  if (!dir.existsSync()) return;
  final path = Directory(dir.resolveSymbolicLinksSync());
  final root = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
  if (path.parent.path != root.path || !path.path.split(Platform.pathSeparator).last.startsWith('community-report-')) {
    throw StateError('测试目录不在指定临时目录');
  }
  path.deleteSync(recursive: true);
}

void main() {
  test('pending report survives a new store instance and is isolated by account and server', () async {
    final dir = await Directory.systemTemp.createTemp('community-report-test-');
    addTearDown(() => cleanupAddedDirectory(dir));
    final first = ReportStore(directory: () async => dir);
    final body = <String, dynamic>{
      'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam',
      'note': '仅本人举报说明', 'intentId': 'report-test-1',
    };
    await first.save('https://one.example', 'user-a', 102, 3, body);
    final reopened = ReportStore(directory: () async => dir);
    expect(await reopened.load('https://one.example', 'user-a', 102, 3), body);
    expect(await reopened.load('https://one.example', 'user-b', 102, 3), isNull);
    expect(await reopened.load('https://two.example', 'user-a', 102, 3), isNull);
    expect(await reopened.load('https://one.example', 'user-a', 102, 4), isNull);
    await reopened.clearIfMatches('https://one.example', 'user-a', 102, 3, 'other');
    expect(await reopened.load('https://one.example', 'user-a', 102, 3), body);
    await reopened.clearIfMatches('https://one.example', 'user-a', 102, 3, 'report-test-1');
    expect(await reopened.load('https://one.example', 'user-a', 102, 3), isNull);
  });

  test('a damaged pending record is rejected instead of treated as a new report', () async {
    final dir = await Directory.systemTemp.createTemp('community-report-corrupt-');
    addTearDown(() => cleanupAddedDirectory(dir));
    final store = ReportStore(directory: () async => dir);
    await store.save('https://one.example', 'user-a', 102, 3, {
      'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': '合成说明', 'intentId': 'test-1',
    });
    final file = await Directory('${dir.path}${Platform.pathSeparator}pending-reports').list().single as File;
    await file.writeAsString('{');
    await expectLater(store.load('https://one.example', 'user-a', 102, 3), throwsFormatException);
    final oldFingerprint = await store.fingerprint('https://one.example', 'user-a', 102, 3);
    await file.writeAsString('{changed');
    expect(await store.discardIfFingerprint('https://one.example', 'user-a', 102, 3, oldFingerprint!), isFalse);
    expect(await file.exists(), isTrue);
    final current = await store.fingerprint('https://one.example', 'user-a', 102, 3);
    expect(await store.discardIfFingerprint('https://one.example', 'user-a', 102, 3, current!), isTrue);
    expect(await file.exists(), isFalse);
  });

  test('account cleanup removes only identifiable matching reports and preserves unknown legacy records', () async {
    final dir = await Directory.systemTemp.createTemp('community-report-cleanup-');
    addTearDown(() => cleanupAddedDirectory(dir));
    final store = ReportStore(directory: () async => dir);
    Map<String, dynamic> item(int topic) => {
      'topicId': topic, 'postNumber': 3, 'ruleCode': 'spam', 'note': '说明', 'intentId': 'test-$topic',
    };
    await store.save('https://one.example', 'user-a', 102, 3, item(102));
    await store.save('https://one.example', 'user-a', 103, 3, item(103));
    await store.save('https://one.example', 'user-b', 102, 3, item(102));
    await store.save('https://two.example', 'user-a', 102, 3, item(102));
    final folder = Directory('${dir.path}${Platform.pathSeparator}pending-reports');
    final unknown = File('${folder.path}${Platform.pathSeparator}${'f' * 64}.json');
    await unknown.writeAsString('{broken');
    final result = await store.clearAccount('https://one.example', 'user-a');
    expect(result.removed, 2);
    expect(result.unidentifiable, 1);
    expect(await store.load('https://one.example', 'user-a', 102, 3), isNull);
    expect(await store.load('https://one.example', 'user-b', 102, 3), item(102));
    expect(await store.load('https://two.example', 'user-a', 102, 3), item(102));
    expect(await unknown.readAsString(), '{broken');
  });

  test('account cleanup waits for an earlier save whose directory is unresolved', () async {
    final dir = await Directory.systemTemp.createTemp('community-report-queue-');
    addTearDown(() => cleanupAddedDirectory(dir));
    final directory = Completer<Directory>();
    final first = ReportStore(directory: () => directory.future);
    final second = ReportStore(directory: () async => dir);
    final body = {'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': '说明', 'intentId': 'test'};
    final saving = first.save('https://example.test', 'user-a', 102, 3, body);
    final cleaning = second.clearAccount('https://example.test', 'user-a');
    directory.complete(dir);
    await saving;
    final result = await cleaning;
    expect(result.removed, 1);
    expect(await second.load('https://example.test', 'user-a', 102, 3), isNull);
  });

  test('account cleanup reports a storage failure', () async {
    final store = ReportStore(directory: () async => throw const FileSystemException('storage unavailable'));
    await expectLater(store.clearAccount('https://failure.test', 'user-a'), throwsA(isA<FileSystemException>()));
  });
}
