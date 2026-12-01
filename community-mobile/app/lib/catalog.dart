import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';

class DemoBundle {
  DemoBundle(this.raw);

  final Map<String, dynamic> raw;

  factory DemoBundle.parse(String source) {
    return DemoBundle(jsonDecode(source) as Map<String, dynamic>);
  }

  factory DemoBundle.loadFile(String path) {
    return DemoBundle.parse(File(path).readAsStringSync());
  }

  static Future<DemoBundle> loadAsset([String asset = 'assets/demo.json']) async {
    final source = await rootBundle.loadString(asset);
    return DemoBundle.parse(source);
  }

  List<int> get topTopicIds => (raw['topTopicIds'] as List).map((item) => item as int).toList();

  List<Map<String, dynamic>> get news {
    final home = raw['home'] as Map<String, dynamic>;
    return (home['news'] as List).cast<Map<String, dynamic>>();
  }

  List<Map<String, dynamic>> get topTopics {
    final home = raw['home'] as Map<String, dynamic>;
    return (home['topTopics'] as List).cast<Map<String, dynamic>>();
  }

  String get topicsState => (raw['home'] as Map<String, dynamic>)['topicsState'] as String;

  Map<String, dynamic> get problem => raw['problemQA'] as Map<String, dynamic>;

  Map<String, dynamic> get floorLink => raw['floor'] as Map<String, dynamic>;

  Map<String, dynamic>? discussion(int topicId) {
    if (topicId != 102) return null;
    return raw['discussion102'] as Map<String, dynamic>;
  }

  List<Map<String, dynamic>> search(String query) {
    final trimmed = query.trim();
    if (trimmed.isEmpty) return const [];
    final saved = raw['searchShulun'] as Map<String, dynamic>;
    if (trimmed == saved['query']) {
      return (saved['items'] as List).cast<Map<String, dynamic>>();
    }
    return const [];
  }

  List<Map<String, dynamic>> get communities {
    final groups = (raw['communities'] as Map<String, dynamic>)['groups'] as List;
    final rows = <Map<String, dynamic>>[];
    for (final group in groups.cast<Map<String, dynamic>>()) {
      rows.addAll((group['communities'] as List).cast<Map<String, dynamic>>());
    }
    return rows;
  }
}
