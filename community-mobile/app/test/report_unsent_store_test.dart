import 'dart:async';
import 'dart:io';

import 'package:community_app/report_store.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('unsent report survives restart and remains isolated from pending reports', () async {
    final dir = await Directory.systemTemp.createTemp('report-unsent-test-');
    addTearDown(() {
      final resolved = Directory(dir.resolveSymbolicLinksSync());
      final temp = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
      if (resolved.parent.path != temp.path || !resolved.path.split(Platform.pathSeparator).last.startsWith('report-unsent-test-')) {
        throw StateError('unexpected test directory');
      }
      resolved.deleteSync(recursive: true);
    });
    final first = ReportStore(directory: () async => dir);
    final revision = await first.saveUnsent('https://one.example', 'a', 102, 3,
        rule: 'spam', note: '未提交的说明', intentId: 'intent-a', expected: Future.value(null));
    final reopened = ReportStore(directory: () async => dir);
    final draft = await reopened.loadUnsent('https://one.example', 'a', 102, 3);
    expect(draft.data!['note'], '未提交的说明');
    expect(draft.data!['ruleCode'], 'spam');
    expect(draft.revision, revision);
    expect((await reopened.loadUnsent('https://one.example', 'b', 102, 3)).data, isNull);
    expect((await reopened.loadUnsent('https://two.example', 'a', 102, 3)).data, isNull);
    expect((await reopened.loadUnsent('https://one.example', 'a', 102, 4)).data, isNull);
    expect(await reopened.load('https://one.example', 'a', 102, 3), isNull);
    await expectLater(reopened.saveUnsent('https://one.example', 'a', 102, 3,
        rule: 'spam', note: '旧写入', intentId: 'intent-a', expected: Future.value(null)), throwsA(isA<Exception>()));
    expect((await reopened.loadUnsent('https://one.example', 'a', 102, 3)).data!['note'], '未提交的说明');
    await reopened.saveUnsent('https://one.example', 'b', 102, 3,
        rule: null, note: '另一账号', intentId: 'intent-b', expected: Future.value(null));
    await reopened.saveUnsent('https://two.example', 'a', 102, 3,
        rule: null, note: '另一服务', intentId: 'intent-c', expected: Future.value(null));
    await reopened.save('https://one.example', 'a', 102, 3, {
      'topicId': 102, 'postNumber': 3, 'ruleCode': 'spam', 'note': '待确认', 'intentId': 'sent-a',
    });
    await reopened.clearAccount('https://one.example', 'a');
    expect((await reopened.loadUnsent('https://one.example', 'a', 102, 3)).data, isNull);
    expect(await reopened.load('https://one.example', 'a', 102, 3), isNull);
    expect((await reopened.loadUnsent('https://one.example', 'b', 102, 3)).data!['note'], '另一账号');
    expect((await reopened.loadUnsent('https://two.example', 'a', 102, 3)).data!['note'], '另一服务');
  });

  test('account cleanup waits for queued draft save', () async {
    final dir = await Directory.systemTemp.createTemp('report-unsent-test-');
    addTearDown(() {
      final resolved = Directory(dir.resolveSymbolicLinksSync());
      final temp = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
      if (resolved.parent.path != temp.path || !resolved.path.split(Platform.pathSeparator).last.startsWith('report-unsent-test-')) {
        throw StateError('unexpected test directory');
      }
      resolved.deleteSync(recursive: true);
    });
    final directory = Completer<Directory>();
    final first = ReportStore(directory: () => directory.future);
    final second = ReportStore(directory: () async => dir);
    final saving = first.saveUnsent('https://one.example', 'a', 102, 3,
        rule: null, note: '待清理', intentId: 'intent-a', expected: Future.value(null));
    final clearing = second.clearAccount('https://one.example', 'a');
    directory.complete(dir);
    await saving;
    await clearing;
    expect((await second.loadUnsent('https://one.example', 'a', 102, 3)).data, isNull);
  });

  test('rapid edits are saved in order and retain the latest text', () async {
    final dir = await Directory.systemTemp.createTemp('report-unsent-test-');
    addTearDown(() {
      final resolved = Directory(dir.resolveSymbolicLinksSync());
      final temp = Directory(Directory.systemTemp.resolveSymbolicLinksSync());
      if (resolved.parent.path != temp.path || !resolved.path.split(Platform.pathSeparator).last.startsWith('report-unsent-test-')) {
        throw StateError('unexpected test directory');
      }
      resolved.deleteSync(recursive: true);
    });
    final store = ReportStore(directory: () async => dir);
    final first = store.saveUnsent('https://one.example', 'a', 102, 3,
        rule: null, note: '一', intentId: 'intent-a', expected: Future.value(null));
    final second = store.saveUnsent('https://one.example', 'a', 102, 3,
        rule: 'spam', note: '一二', intentId: 'intent-a', expected: first);
    final third = store.saveUnsent('https://one.example', 'a', 102, 3,
        rule: 'spam', note: '一二三', intentId: 'intent-a', expected: second);
    await Future.wait([first, second, third]);
    final draft = await store.loadUnsent('https://one.example', 'a', 102, 3);
    expect(draft.data!['note'], '一二三');
    expect(draft.data!['ruleCode'], 'spam');
  });
}
