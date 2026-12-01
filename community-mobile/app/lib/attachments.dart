class PublicAttachment {
  const PublicAttachment({required this.id, required this.name, required this.mediaType, required this.path});

  final String id;
  final String name;
  final String mediaType;
  final String path;
}

List<PublicAttachment> publicAttachments(Object? value) {
  if (value is! List) return const [];
  final seen = <String>{};
  final result = <PublicAttachment>[];
  for (final raw in value) {
    if (raw is! Map) continue;
    final id = raw['id'];
    final name = raw['name'];
    final type = raw['mediaType'];
    final size = raw['size'];
    final path = raw['contentPath'];
    if (id is! String || !RegExp(r'^[A-Za-z0-9_-]{1,80}$').hasMatch(id) || seen.contains(id) ||
        name is! String || name.trim().isEmpty || name.length > 200 ||
        (type != 'image/png' && type != 'application/pdf') || size is! int ||
        size < 1 || size > 2097152 || path != '/api/v1/attachments/$id/content') {
      continue;
    }
    seen.add(id);
    result.add(PublicAttachment(id: id, name: name, mediaType: type as String, path: path as String));
  }
  return result;
}
