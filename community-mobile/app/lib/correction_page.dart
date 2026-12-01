part of 'read_path.dart';

int _correctionIntentSequence = 0;
String _newCorrectionIntent() =>
    'app-correction-${DateTime.now().microsecondsSinceEpoch}-${_correctionIntentSequence++}';

class CorrectionPage extends StatefulWidget {
  const CorrectionPage({super.key, required this.api, this.topicId, this.postNumber});
  final CommunityApi? api;
  final int? topicId;
  final int? postNumber;

  @override
  State<CorrectionPage> createState() => _CorrectionPageState();
}

class _CorrectionPageState extends State<CorrectionPage> with RouteAware, WidgetsBindingObserver {
  final body = TextEditingController();
  final reason = TextEditingController();
  late final String? owner = _accountKey(widget.api?.user);
  late final String? token = widget.api?.token;
  late final String? server = widget.api?.origin;
  ModalRoute<dynamic>? route;
  int? topicId, postNumber, version;
  String intent = _newCorrectionIntent();
  bool loading = true, ready = false, busy = false, pending = false, done = false, hasDraft = false;
  bool allowPop = false, historyLoading = false, dialogOpen = false;
  int writes = 0, epoch = 0;
  Object? diskError;
  Future<String?>? revision;
  String message = '';
  List<Map<String, dynamic>> history = [];

  bool get sameSession => widget.api != null && token != null && owner != null && owner!.trim().isNotEmpty &&
      widget.api!.token == token && _accountKey(widget.api!.user) == owner &&
      widget.api!.origin == server && !widget.api!.accountClosedLocally(owner);
  bool current(int operation) => mounted && sameSession && epoch == operation && (route?.isCurrent ?? true);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.api?.sessionInvalidations.addListener(sessionChanged);
    WidgetsBinding.instance.addPostFrameCallback((_) { if (mounted) load(); });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final next = ModalRoute.of(context);
    if (next != route) {
      _communityRouteObserver.unsubscribe(this);
      route = next;
      if (next != null) _communityRouteObserver.subscribe(this, next);
    }
  }

  void sessionChanged() {
    if (!mounted) return;
    epoch++;
    setState(() { busy = false; history = []; message = diskError == null ? '登录状态已变化，原草稿仍归原账号。'
        : '登录状态已变化，草稿尚未保存；请返回原账号后复制内容。'; });
  }

  @override
  void didPushNext() { if (!dialogOpen) epoch++; }
  @override
  void didPopNext() {
    if (!mounted) return;
    if (dialogOpen) return;
    if (!sameSession) { sessionChanged(); return; }
    if (loading) { load(); return; }
    if (busy) setState(() { busy = false; message = '操作已中断，请先核对上次提交。'; });
    if (historyLoading) setState(() => historyLoading = false);
  }
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.hidden) {
      epoch++;
    } else if (state == AppLifecycleState.resumed && mounted && (route?.isCurrent ?? true)) {
      if (!sameSession) { sessionChanged(); return; }
      if (loading) { load(); return; }
      if (busy) setState(() { busy = false; message = '操作已中断，请先核对上次提交。'; });
      if (historyLoading) setState(() => historyLoading = false);
    }
  }

  @override
  void dispose() {
    epoch++;
    widget.api?.sessionInvalidations.removeListener(sessionChanged);
    _communityRouteObserver.unsubscribe(this);
    WidgetsBinding.instance.removeObserver(this);
    body.dispose();
    reason.dispose();
    super.dispose();
  }

  Future<void> load() async {
    final api = widget.api, store = widget.api?.accountDraftStore;
    if (!sameSession || api == null || store == null) {
      if (mounted) setState(() { loading = false; message = store == null ? '本机草稿存储不可用，无法提交更正。' : '请先登录。'; });
      return;
    }
    final operation = ++epoch;
    setState(() { loading = true; ready = false; diskError = null; });
    try {
      final snapshot = await store.load(server!, owner!, 'correction');
      if (!current(operation)) return;
      final draft = snapshot.data;
      revision = Future.value(snapshot.revision);
      if (draft != null) {
        hasDraft = true;
        if ((widget.topicId != null || widget.postNumber != null) &&
            (widget.topicId != draft['topicId'] || widget.postNumber != draft['postNumber'])) {
          setState(() { loading = false; message = '已有其他楼层的更正草稿，请从“我的楼层更正”继续。'; });
          return;
        }
        topicId = draft['topicId'] as int;
        postNumber = draft['postNumber'] as int;
        version = draft['version'] as int;
        body.text = draft['body'] as String;
        reason.text = draft['reason'] as String;
        intent = draft['intent'] as String;
        pending = draft['pending'] as bool;
        done = draft['submitted'] as bool;
        setState(() { loading = false; ready = true; message = pending ? '上次提交结果未确认，请先查询。'
            : done ? '此前更正已确认，请查看更正记录。' : '已恢复本机更正草稿。'; });
        return;
      }
      if (widget.topicId == null && widget.postNumber == null) {
        setState(() { loading = false; message = '暂无本机更正草稿，可查看已提交的记录。'; });
        return;
      }
      if (widget.topicId == null || widget.postNumber == null || widget.topicId! < 1 || widget.postNumber! < 1) {
        setState(() { loading = false; message = '楼层链接无效。'; });
        return;
      }
      Map<String, dynamic> fresh;
      try {
        fresh = await api.getPublic('/api/v1/discussions/${widget.topicId}?postNumber=${widget.postNumber}');
      } catch (_) {
        if (current(operation)) setState(() { loading = false; message = '原楼暂时无法读取，请重试。'; });
        return;
      }
      if (!current(operation)) return;
      final list = fresh['posts'];
      final matches = list is List ? list.whereType<Map>().where((p) => p['topicId'] == widget.topicId && p['postNumber'] == widget.postNumber).toList() : <Map>[];
      final post = matches.length == 1 ? matches.single : null;
      if (fresh['topic'] is! Map || (fresh['topic'] as Map)['id'] != widget.topicId ||
          fresh['targetState'] != 'visible' || fresh['targetPostNumber'] != widget.postNumber || post == null ||
          post['author'] is! Map || (post['author'] as Map)['handle'] != api.user?['handle'] ||
          post['version'] is! int || (post['version'] as int) < 1 || post['sourceMarkdown'] is! String) {
        setState(() { loading = false; message = '原楼不可用、不是本人楼层，或当前服务不支持更正。'; });
        return;
      }
      topicId = widget.topicId; postNumber = widget.postNumber; version = post['version'] as int;
      body.text = post['sourceMarkdown'] as String;
      setState(() { loading = false; ready = true; message = ''; });
    } catch (_) {
      if (!current(operation)) return;
      setState(() { loading = false; diskError = StateError('读取失败'); message = '原楼或本机草稿无法读取，原记录已保留。'; });
    }
  }

  Map<String, dynamic> draft(bool pendingValue) => {'topicId': topicId, 'postNumber': postNumber,
    'version': version, 'body': body.text, 'reason': reason.text, 'intent': intent,
    'pending': pendingValue, 'submitted': false};

  Future<bool> persist(bool pendingValue) async {
    final store = widget.api?.accountDraftStore;
    if (!sameSession || store == null || revision == null || topicId == null || postNumber == null || version == null) return false;
    final next = store.save(server!, owner!, 'correction', draft(pendingValue), expected: revision!);
    revision = next;
    if (mounted) setState(() => writes++);
    try {
      await next;
      if (mounted && sameSession) setState(() { hasDraft = true; diskError = null; });
      return true;
    } catch (error) {
      if (mounted && sameSession) setState(() { diskError = error; message = '草稿未能保存或已在其他页面更改，当前内容仍在页面中。'; });
      return false;
    } finally {
      if (mounted) setState(() => writes--);
    }
  }

  void edited() {
    if (!sameSession || !ready || pending || busy || done || diskError != null) return;
    unawaited(persist(false));
  }

  bool validReceipt(Map<String, dynamic> value) {
    final state = value['state'], currentVersion = value['version'];
    return (!value.containsKey('found') || value['found'] == true && value['kind'] == 'correction') &&
      value['correctionId'] is int && (value['correctionId'] as int) > 0 &&
      value['topicId'] == topicId && value['postNumber'] == postNumber &&
      {'pending', 'published', 'returned'}.contains(state) && currentVersion is int &&
      currentVersion >= version! && (state != 'published' || currentVersion > version!);
  }

  Future<void> submit() async {
    final api = widget.api, store = widget.api?.accountDraftStore;
    if (!sameSession || api == null || store == null || !ready || busy || done || writes > 0 || diskError != null) return;
    if (api.user?['emailVerified'] != true) { setState(() => message = '验证邮箱后才能提交更正。'); return; }
    if (body.text.trim().isEmpty || reason.text.trim().isEmpty || body.text.length > 50000 || reason.text.length > 500) {
      setState(() => message = '请填写更正正文和理由。'); return;
    }
    final operation = epoch;
    final recovering = pending;
    setState(() { busy = true; message = ''; });
    try {
      if (!recovering) {
        final capability = await api.getPublic('/api/v1/capabilities');
        if (!current(operation)) return;
        if (capability['postCorrection'] != true) {
          setState(() => message = '当前服务尚不能确认支持楼层更正，草稿已保留。'); return;
        }
        final saved = await persist(true);
        if (!current(operation)) return;
        if (!saved) { setState(() => message = '无法保存提交记录，本次未发送。'); return; }
        setState(() => pending = true);
      }
      Map<String, dynamic>? receipt;
      if (recovering) {
        final status = await api.submissionStatus(kind: 'correction', intentId: intent);
        if (!current(operation)) return;
        if (status['found'] == true) {
          receipt = status;
        } else if (status['found'] != false) {
          setState(() => message = '提交状态无法核对，草稿已保留。'); return;
        }
      }
      receipt ??= await api.correctFloor(topicId: topicId!, postNumber: postNumber!, expectedVersion: version!,
        sourceMarkdown: body.text, reason: reason.text, intentId: intent);
      if (!current(operation)) return;
      if (!validReceipt(receipt)) { setState(() => message = '提交回执无法核对，草稿已保留。'); return; }
      final removed = await store.discard(server!, owner!, 'correction', expected: revision!);
      if (!current(operation)) return;
      if (!removed) { setState(() => message = '本机草稿已变化，请再次核对提交。'); return; }
      final label = switch (receipt['state']) { 'published' => '已公开', 'pending' => '待审，原楼保持不变', _ => '已退回，请查看更正记录' };
      setState(() { pending = false; done = true; hasDraft = false; message = '$label。讨论 $topicId 第 $postNumber 楼。'; });
    } on ApiException catch (error) {
      if (!current(operation)) return;
      final definitive = error.status > 0 && error.status < 500 &&
          (error.status != 409 || {'version_conflict', 'correction_pending'}.contains(error.code));
      if (definitive && pending) {
        final saved = await persist(false);
        if (!current(operation)) return;
        if (saved) pending = false;
      }
      setState(() => message = definitive ? error.message : '提交结果尚未确认或存在冲突，请先查询，草稿已保留。');
    } catch (_) {
      if (current(operation)) setState(() => message = '操作结果暂时无法确认，草稿已保留。');
    } finally {
      if (current(operation)) setState(() => busy = false);
    }
  }

  Future<void> refreshHistory() async {
    final api = widget.api;
    if (!sameSession || api == null || historyLoading) return;
    final operation = epoch;
    setState(() { historyLoading = true; history = []; });
    try {
      final result = await api.getMine('/api/v1/me/corrections');
      if (!current(operation)) return;
      if (result['items'] is! List) throw const FormatException('invalid history');
      final items = (result['items'] as List).whereType<Map>().where((item) =>
        item['correctionId'] is int && item['topicId'] is int && item['postNumber'] is int &&
        (item['correctionId'] as int) > 0 && (item['topicId'] as int) > 0 && (item['postNumber'] as int) > 0)
        .map((item) => Map<String, dynamic>.from(item)).toList();
      setState(() { history = items; message = items.isEmpty ? '还没有更正记录。' : ''; });
    } catch (_) {
      if (current(operation)) setState(() => message = '更正记录暂不可用，请重试。');
    } finally {
      if (current(operation)) setState(() => historyLoading = false);
    }
  }

  Future<void> discard() async {
    final store = widget.api?.accountDraftStore;
    if (!sameSession || store == null || busy || writes > 0) return;
    final operation = epoch;
    try {
      final fingerprint = await store.fingerprint(server!, owner!, 'correction');
      if (!mounted || !current(operation) || fingerprint == null) return;
      dialogOpen = true;
      bool? confirmed;
      try {
        confirmed = await showDialog<bool>(context: context, builder: (dialog) => AlertDialog(
          title: const Text('放弃本机更正草稿？'),
          content: Text(pending ? '上次提交可能已经生效，请先查询记录。放弃草稿不会撤回已经提交的更正。' : '放弃后本机草稿无法恢复，已提交的更正不会撤回。'),
          actions: [TextButton(onPressed: () => Navigator.pop(dialog, false), child: const Text('取消')),
            TextButton(onPressed: () => Navigator.pop(dialog, true), child: const Text('确认放弃'))],
        ));
      } finally { dialogOpen = false; }
      if (!current(operation) || confirmed != true || busy || writes > 0) return;
      final removed = await store.discard(server!, owner!, 'correction', expected: Future.value(fingerprint));
      if (!current(operation)) return;
      if (!removed) { setState(() => message = '草稿已变化，请重新核对。'); return; }
      setState(() { ready = false; pending = false; hasDraft = false; diskError = null;
        message = '本机草稿已放弃。若曾提交，请在更正记录中核对。'; });
    } catch (_) {
      if (current(operation)) setState(() => message = '无法清除草稿，原记录已保留。');
    }
  }

  Widget guardBack(Widget child) {
    return PopScope<void>(
      canPop: allowPop || (writes == 0 && diskError == null),
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop || !mounted) return;
        if (writes > 0) { ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('正在保存草稿，请稍候。'))); return; }
        final confirm = await showDialog<bool>(context: context, builder: (dialog) => AlertDialog(
          title: const Text('草稿尚未保存'), content: const Text('离开可能丢失当前内容，请先复制或检查存储。'),
          actions: [TextButton(onPressed: () => Navigator.pop(dialog, false), child: const Text('继续编辑')),
            TextButton(onPressed: () => Navigator.pop(dialog, true), child: const Text('仍要离开'))]));
        if (!mounted || confirm != true) return;
        setState(() => allowPop = true);
        WidgetsBinding.instance.addPostFrameCallback((_) { if (mounted) Navigator.of(context).maybePop(); });
      },
      child: child,
    );
  }

  @override
  Widget build(BuildContext context) {
    if (!sameSession) {
      return guardBack(Scaffold(appBar: AppBar(title: const Text('楼层更正')),
        body: Center(child: Text(diskError == null ? '登录状态已变化，请重新打开；原草稿仍归原账号。'
            : '登录状态已变化，草稿尚未保存；请返回原账号后复制内容。'))));
    }
    return guardBack(Scaffold(appBar: AppBar(title: const Text('楼层更正')), body: ListView(padding: const EdgeInsets.all(16), children: [
        if (topicId != null && postNumber != null) Text('讨论 $topicId · 第 $postNumber 楼'),
        if (loading) const Text('正在读取…'),
        if (message.isNotEmpty) Text(message, key: const Key('correction-message')),
        if (!loading && !ready && !hasDraft && diskError == null && widget.topicId != null && widget.postNumber != null)
          ListTile(key: const Key('retry-correction-floor'), title: const Text('重新核对原楼'), onTap: load),
        if (ready) ...[
          const Text('需要预审时，原楼会保留，直到更正通过审核。'),
          TextField(key: const Key('correction-body'), controller: body, minLines: 4, maxLines: 12,
            maxLength: 50000, enabled: !busy && !pending && !done, decoration: const InputDecoration(labelText: '更正正文'), onChanged: (_) => edited()),
          TextField(key: const Key('correction-reason'), controller: reason, minLines: 2, maxLines: 4,
            maxLength: 500, enabled: !busy && !pending && !done, decoration: const InputDecoration(labelText: '更正理由'), onChanged: (_) => edited()),
          _ContentPreview(controller: body, api: widget.api, name: 'correction'),
          ListTile(key: const Key('correction-submit'),
            title: Text(busy ? '处理中…' : pending ? '查询或重试上次提交' : done ? '已确认提交' : '提交更正'),
            onTap: busy || done || writes > 0 || diskError != null ? null : submit),
        ],
        if (hasDraft || diskError != null) ListTile(key: const Key('discard-correction'), title: const Text('放弃本机草稿'), onTap: busy ? null : discard),
        ListTile(key: const Key('correction-history'), title: Text(historyLoading ? '正在读取…' : '查看我的更正记录'), onTap: historyLoading ? null : refreshHistory),
        for (final item in history) ListTile(
          title: Text('讨论 ${item['topicId']} 第 ${item['postNumber']} 楼 · ${switch (item['state']) { 'pending' => '待审核', 'published' => '已发布', 'returned' => '已退回', _ => '状态待核对' }}'),
          subtitle: SelectableText('更正理由：${item['reason'] ?? ''}${item['reviewReason'] is String && (item['reviewReason'] as String).isNotEmpty ? '\n审核说明：${item['reviewReason']}' : ''}${item['sourceMarkdown'] is String && (item['sourceMarkdown'] as String).isNotEmpty ? '\n${item['sourceMarkdown']}' : ''}'),
          onTap: () => _pushRestorableRoute(context, {'type': 'discussion', 'topicId': item['topicId'], 'postNumber': item['postNumber']}),
        ),
      ])));
  }
}
