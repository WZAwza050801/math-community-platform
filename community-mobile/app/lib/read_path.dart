import 'dart:convert';
import 'dart:async';

import 'package:community_app/catalog.dart';
import 'package:community_app/attachments.dart';
import 'package:community_app/community_api.dart';
import 'package:community_app/reply_draft_store.dart';
import 'package:flutter/services.dart';
import 'package:flutter/rendering.dart' show ScrollDirection;
import 'package:flutter_math_fork/flutter_math.dart';
import 'package:material_ui/material_ui.dart';

part 'correction_page.dart';

final RouteObserver<ModalRoute<dynamic>> _communityRouteObserver = RouteObserver<ModalRoute<dynamic>>();

String _topicKindLabel(Object? kind) => switch (kind) {
  null => '',
  'discussion' => '普通讨论',
  'proof_attempt' => '证明尝试',
  'new_question' => '新问题',
  _ => '类型未识别',
};

class CommunityApp extends StatelessWidget {
  const CommunityApp({super.key, required this.bundle, this.api});

  final DemoBundle bundle;
  final CommunityApi? api;

  @override
  Widget build(BuildContext context) {
    return CommunityScope(
      bundle: bundle,
      api: api,
      child: MaterialApp(
        title: '数学社区',
        restorationScopeId: 'math-community',
        navigatorObservers: [_communityRouteObserver],
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF2AA8C4)),
        ),
        home: HomeShell(bundle: bundle, api: api),
      ),
    );
  }
}

class CommunityScope extends InheritedWidget {
  const CommunityScope({
    super.key,
    required this.bundle,
    required this.api,
    required super.child,
  });

  final DemoBundle bundle;
  final CommunityApi? api;

  static CommunityScope of(BuildContext context) {
    return context.dependOnInheritedWidgetOfExactType<CommunityScope>()!;
  }

  @override
  bool updateShouldNotify(CommunityScope oldWidget) => api != oldWidget.api;
}

mixin _PublicReadLifecycle<T extends StatefulWidget> on State<T>, RouteAware, WidgetsBindingObserver {
  ModalRoute<dynamic>? _readRoute;
  int _readEpoch = 0;

  Future<void> reload();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final route = ModalRoute.of(context);
    if (route != _readRoute) {
      _communityRouteObserver.unsubscribe(this);
      _readRoute = route;
      if (route != null) _communityRouteObserver.subscribe(this, route);
    }
  }

  @override
  void didPushNext() => _readEpoch++;

  @override
  void didPopNext() { reload(); }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.hidden) {
      _readEpoch++;
    } else if (state == AppLifecycleState.resumed && _readRoute?.isCurrent == true) {
      reload();
    }
  }

  @override
  void dispose() {
    _communityRouteObserver.unsubscribe(this);
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
}

void _pushRestorableRoute(
  BuildContext context,
  Map<String, Object?> arguments,
) {
  Navigator.of(context)
      .restorablePush<void>(_restoreCommunityRoute, arguments: arguments);
}

// Flutter requires restorable route builders to be static entry points.
// https://api.flutter.dev/flutter/widgets/Navigator/restorablePush.html
@pragma('vm:entry-point')
Route<void> _restoreCommunityRoute(BuildContext context, Object? arguments) {
  final args = Map<String, Object?>.from(arguments! as Map);
  final scope = CommunityScope.of(context);
  final bundle = scope.bundle;
  final api = scope.api;
  final Widget page = switch (args['type']) {
    'search' => SearchPage(bundle: bundle, api: api),
    'news' => NewsPage(bundle: bundle, slug: args['slug'] as String, api: api),
    'discussion' => DiscussionPage(
      bundle: bundle,
      topicId: args['topicId'] as int,
      postNumber: args['postNumber'] as int,
      api: api,
    ),
    'correction' => CorrectionPage(api: api, topicId: args['topicId'] as int?, postNumber: args['postNumber'] as int?),
    'problem' => ProblemPage(
      bundle: bundle,
      uid: args['uid'] as String,
      returnTopicId: args['returnTopicId'] as int?,
      returnPostNumber: args['returnPostNumber'] as int?,
      api: api,
    ),
    'source' => SourcePage(
      bundle: bundle,
      sourceId: args['sourceId'] as String,
      api: api,
    ),
    'public-profile' => PublicProfilePage(handle: args['handle'] as String),
    'community' => CommunityPage(
      bundle: bundle,
      slug: args['slug'] as String,
      name: args['name'] as String,
      empty: args['empty'] == true,
      api: api,
    ),
    _ => throw ArgumentError.value(args['type'], 'type', '未知的恢复路由'),
  };
  return MaterialPageRoute<void>(builder: (_) => page);
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key, required this.bundle, this.api});

  final DemoBundle bundle;
  final CommunityApi? api;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> with RestorationMixin {
  final RestorableInt index = RestorableInt(0);
  final accountTabKey = GlobalKey<_AccountTabState>();

  @override
  String get restorationId => 'home-shell';

  @override
  void restoreState(RestorationBucket? oldBucket, bool initialRestore) {
    registerForRestoration(index, 'selected-tab');
  }

  @override
  void dispose() {
    index.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      NewsTab(bundle: widget.bundle, api: widget.api),
      CommunityTab(bundle: widget.bundle, api: widget.api),
      ProblemTab(bundle: widget.bundle, api: widget.api),
      AccountTab(key: accountTabKey, api: widget.api),
    ];
    return Scaffold(
      appBar: AppBar(
        title: const Text('数学社区'),
        actions: [
          IconButton(
            key: const Key('open-search'),
            tooltip: '搜索',
            onPressed: () {
              _pushRestorableRoute(context, {'type': 'search'});
            },
            icon: const Icon(Icons.search),
          ),
        ],
      ),
      body: pages[index.value],
      bottomNavigationBar: NavigationBar(
        selectedIndex: index.value,
        onDestinationSelected: (value) async {
          if (index.value == 3 && value != 3 &&
              !(await (accountTabKey.currentState?.canLeaveAccount() ?? Future.value(true)))) {
            return;
          }
          if (mounted) setState(() => index.value = value);
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.article_outlined),
            label: '新闻',
          ),
          NavigationDestination(icon: Icon(Icons.forum_outlined), label: '社区'),
          NavigationDestination(icon: Icon(Icons.functions), label: '开放问题'),
          NavigationDestination(icon: Icon(Icons.person_outline), label: '我的'),
        ],
      ),
    );
  }
}

class NewsTab extends StatefulWidget {
  const NewsTab({super.key, required this.bundle, this.api});

  final DemoBundle bundle;
  final CommunityApi? api;

  @override
  State<NewsTab> createState() => _NewsTabState();
}

class _NewsTabState extends State<NewsTab> {
  late List<Map<String, dynamic>> news = widget.api == null ? widget.bundle.news : [];
  late List<Map<String, dynamic>> topTopics = widget.api == null ? widget.bundle.topTopics : [];
  late String topicsState = widget.api == null ? widget.bundle.topicsState : 'loading';
  String message = '';
  bool loading = false;
  bool failed = false;
  int requestEpoch = 0;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    final api = widget.api;
    if (api == null) return;
    final epoch = ++requestEpoch;
    setState(() {
      loading = true;
      failed = false;
      message = '';
      news = [];
      topTopics = [];
      topicsState = 'loading';
    });
    try {
      final home = await api.getPublic('/api/v1/home');
      final fetchedNews = ((home['news'] as List?) ?? const []).cast<Map<String, dynamic>>().toList();
      final fetchedTopics = ((home['topTopics'] as List?) ?? const []).cast<Map<String, dynamic>>().toList();
      if (!mounted || epoch != requestEpoch) return;
      setState(() {
        news = fetchedNews;
        topTopics = fetchedTopics;
        topicsState =
            home['topicsState'] as String? ??
            (topTopics.isEmpty ? 'empty' : 'ok');
        loading = false;
        message = '已与网站首页对齐。';
      });
    } on ApiException catch (error) {
      if (!mounted || epoch != requestEpoch) return;
      setState(() {
        loading = false;
        failed = true;
        message = error.message;
        topicsState = 'error';
      });
    } catch (_) {
      if (!mounted || epoch != requestEpoch) return;
      setState(() {
        loading = false;
        failed = true;
        message = '网站首页暂时不能读取，请重试。';
        topicsState = 'error';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      restorationId: 'news-home',
      children: [
        if (loading) const ListTile(title: Text('正在读取网站首页…')),
        if (message.isNotEmpty)
          ListTile(key: const Key('home-live-message'), title: Text(message)),
        if (widget.api != null)
          ListTile(
            key: const Key('reload-home'),
            title: const Text('重新读取网站首页'),
            onTap: reload,
          ),
        const ListTile(title: Text('学院新闻')),
        if (!loading && !failed && news.isEmpty)
          const ListTile(title: Text('暂时没有公开新闻。'))
        else if (news.isNotEmpty)
          for (final item in news)
            ListTile(
              key: Key('news-${item['slug']}'),
              title: Text(item['title'] as String),
              subtitle: Text((item['sourceName'] as String?) ?? ''),
              onTap: () {
                _pushRestorableRoute(context, {
                  'type': 'news',
                  'slug': item['slug'] as String,
                });
              },
            ),
        const ListTile(title: Text('十大热帖')),
        if (topicsState == 'error' || topicsState == 'unavailable')
          const ListTile(title: Text('热帖暂时不能核对。'))
        else if (!loading && topTopics.isEmpty)
          const ListTile(title: Text('暂无热帖。'))
        else
          for (final topic in topTopics)
            ListTile(
              key: Key('topic-${topic['id']}'),
              title: Text('${topic['rank'] ?? ''} ${topic['title']}'.trim()),
              subtitle: Text((topic['communityName'] as String?) ?? ''),
              onTap: () => openDiscussion(
                context,
                widget.bundle,
                topic['id'] as int,
                1,
                api: widget.api,
              ),
            ),
      ],
    );
  }
}

class NewsPage extends StatefulWidget {
  const NewsPage({
    super.key,
    required this.bundle,
    required this.slug,
    this.api,
  });

  final DemoBundle bundle;
  final String slug;
  final CommunityApi? api;

  @override
  State<NewsPage> createState() => _NewsPageState();
}

class _NewsPageState extends State<NewsPage> with RouteAware, WidgetsBindingObserver, _PublicReadLifecycle<NewsPage> {
  Map<String, dynamic>? item;
  String? error;
  bool loading = false;

  @override
  void initState() {
    super.initState();
    if (widget.api == null) item = _fixtureItem();
    reload();
  }

  Map<String, dynamic>? _fixtureItem() {
    final row = widget.bundle.news
        .cast<Map<String, dynamic>?>()
        .where((item) => item!['slug'] == widget.slug)
        .firstOrNull;
    if (row == null) return null;
    return {
      ...row,
      'problemUids': widget.slug == 'news-demo-01' ? ['Q-A'] : <String>[],
      'discussion': widget.slug == 'news-demo-01'
          ? {'topicId': 102, 'postNumber': 3}
          : null,
    };
  }

  @override
  Future<void> reload() async {
    final api = widget.api;
    if (api == null) return;
    final epoch = ++_readEpoch;
    setState(() {
      item = null;
      error = null;
      loading = true;
    });
    try {
      final result = await api.getPublic('/api/v1/news/${Uri.encodeComponent(widget.slug)}');
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        item = result;
        loading = false;
      });
    } on ApiException catch (exc) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        error = exc.message;
        loading = false;
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        error = '新闻暂时不能读取，请重试。';
        loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final current = item;
    if (current == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('新闻详情')),
        body: Center(
          child: loading
              ? const CircularProgressIndicator()
              : Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(error ?? '这篇内容已经撤下或不存在。'),
                    if (widget.api != null && error != null)
                      TextButton(onPressed: reload, child: const Text('重试')),
                  ],
                ),
        ),
      );
    }
    final problemUids = (current['problemUids'] as List? ?? const [])
        .cast<String>();
    final discussion = current['discussion'] as Map<String, dynamic>?;
    return Scaffold(
      appBar: AppBar(title: Text(current['title'] as String)),
      body: ListView(
        restorationId: 'news-${widget.slug}',
        children: [
          ListTile(title: Text((current['summary'] as String?) ?? '')),
          if (current['body'] is String)
            ListTile(title: Text(current['body'] as String)),
          if (current['sourceName'] is String)
            ListTile(
              title: Text('来源：${current['sourceName']}'),
              subtitle: current['sourceUrl'] is String
                  ? SelectableText(current['sourceUrl'] as String)
                  : null,
            ),
          if (problemUids.isNotEmpty)
            ListTile(
              key: const Key('open-problem'),
              title: Text('查看相关问题 ${problemUids.first}'),
              onTap: () => openProblem(
                context,
                widget.bundle,
                uid: problemUids.first,
                api: widget.api,
              ),
            ),
          if (discussion != null)
            ListTile(
              key: const Key('open-floor'),
              title: Text('进入讨论第 ${discussion['postNumber']} 楼'),
              onTap: () => openDiscussion(
                context,
                widget.bundle,
                discussion['topicId'] as int,
                discussion['postNumber'] as int,
                api: widget.api,
              ),
            ),
        ],
      ),
    );
  }
}

class DiscussionPage extends StatefulWidget {
  const DiscussionPage({
    super.key,
    required this.bundle,
    required this.topicId,
    required this.postNumber,
    this.api,
  });

  final DemoBundle bundle;
  final int topicId;
  final int postNumber;
  final CommunityApi? api;

  @override
  State<DiscussionPage> createState() => _DiscussionPageState();
}

class _DiscussionPageState extends State<DiscussionPage> with RestorationMixin, RouteAware, WidgetsBindingObserver {
  CommunityApi? sessionApi;
  Map<String, dynamic>? discussion;
  String? error;
  bool loading = false;
  int requestEpoch = 0;
  bool attachmentBusy = false;
  int attachmentOperation = 0;
  String attachmentMessage = '';
  bool likeBusy = false;
  bool? myLiked;
  String likeStatus = 'idle';
  String? likeOwner;
  String? likeToken;
  String? likeOrigin;
  int likeReadSequence = 0;
  ModalRoute<dynamic>? observedRoute;
  final replyBody = RestorableTextEditingController();
  final replyExcerpt = RestorableString('');
  final replyImageId = RestorableString('');
  final replyIntent = RestorableString(_newReplyIntent());
  final replyOwner = RestorableStringN(null);
  final replyOrigin = RestorableStringN(null);
  final savedReplyDrafts = RestorableString('[]');
  final replyOpen = RestorableBool(false);
  final replyPending = RestorableBool(false);
  final replySubmitted = RestorableBool(false);
  bool submittingReply = false;
  bool replyImageBusy = false;
  int replyImageOperation = 0;
  Uint8List? replyImageBytes;
  String? replyImageUploadIntent;
  String replyImageMessage = '';
  bool replyRecoveryOpen = false;
  bool replySyncScheduled = false;
  bool replySyncError = false;
  int replyOperation = 0;
  String? replyDiskKey;
  Object? replyDiskStore;
  bool replyDiskLoading = false;
  bool replyDiskScheduled = false;
  bool replyDiskApplying = false;
  bool allowReplyPop = false;
  int replyDiskWrites = 0;
  Object? replyDiskError;
  int replyDiskEpoch = 0;
  Future<String?>? replyDiskRevision;
  String replyMessage = '';

  @override
  String get restorationId => 'reply-${widget.topicId}-${widget.postNumber}';

  @override
  void restoreState(RestorationBucket? oldBucket, bool initialRestore) {
    registerForRestoration(replyBody, 'body');
    registerForRestoration(replyExcerpt, 'excerpt');
    registerForRestoration(replyImageId, 'image-id');
    registerForRestoration(replyIntent, 'intent');
    registerForRestoration(replyOwner, 'owner');
    registerForRestoration(replyOrigin, 'origin');
    registerForRestoration(savedReplyDrafts, 'saved-replies');
    registerForRestoration(replyOpen, 'open');
    registerForRestoration(replyPending, 'pending');
    registerForRestoration(replySubmitted, 'submitted');
    replyBody.value.addListener(onReplyBodyChanged);
  }

  @override
  void dispose() {
    sessionApi?.sessionInvalidations.removeListener(onSessionInvalidated);
    _communityRouteObserver.unsubscribe(this);
    WidgetsBinding.instance.removeObserver(this);
    replyBody.value.removeListener(onReplyBodyChanged);
    replyBody.dispose();
    replyExcerpt.dispose();
    replyImageId.dispose();
    replyIntent.dispose();
    replyOwner.dispose();
    replyOrigin.dispose();
    savedReplyDrafts.dispose();
    replyOpen.dispose();
    replyPending.dispose();
    replySubmitted.dispose();
    super.dispose();
  }

  CommunityApi? get replyApi => widget.api ?? CommunityScope.of(context).api;

  void onSessionInvalidated() {
    if (!mounted) return;
    setState(() {
      likeReadSequence++;
      myLiked = null;
      likeStatus = 'idle';
      likeOwner = null;
      likeToken = null;
      likeOrigin = null;
      if (replyDiskLoading) {
        replyDiskEpoch++;
        replyDiskLoading = false;
        replyDiskKey = null;
        replyDiskStore = null;
        replyDiskRevision = null;
      }
      replyMessage = '登录已失效，请重新登录后恢复回复草稿。';
    });
  }

  void bindSession(CommunityApi? api) {
    if (identical(sessionApi, api)) return;
    sessionApi?.sessionInvalidations.removeListener(onSessionInvalidated);
    sessionApi = api;
    sessionApi?.sessionInvalidations.addListener(onSessionInvalidated);
  }

  String replyStorageKey(CommunityApi api, String owner) =>
      jsonEncode([api.origin, owner, widget.topicId, widget.postNumber]);

  bool replyStorageReady(CommunityApi? api, String? owner) {
    if (api?.replyDraftStore == null) return true;
    return owner != null && replyDiskKey == replyStorageKey(api!, owner) &&
        identical(replyDiskStore, api.replyDraftStore) && !replyDiskLoading && replyDiskError == null;
  }

  void onReplyBodyChanged() {
    if (replyDiskApplying || !replyOpen.value || replyPending.value || replySubmitted.value) return;
    saveReplyToDisk();
  }

  Future<bool> saveReplyToDisk({String? intentOverride, bool? pendingOverride, String? imageOverride}) async {
    final api = replyApi;
    final owner = replyOwner.value;
    final store = api?.replyDraftStore;
    if (store == null) return true;
    if (owner == null || !replyOpen.value || !replyStorageReady(api, owner) || api!.accountClosedLocally(owner) ||
        api.token == null || _accountKey(api.user) != owner || api.origin != replyOrigin.value ||
        replyDiskRevision == null) {
      return false;
    }
    final key = replyStorageKey(api, owner);
    setState(() => replyDiskWrites++);
    final future = store.save(api.origin, owner, widget.topicId, widget.postNumber, {
      'body': replyBody.value.text, 'excerpt': replyExcerpt.value,
      'intent': intentOverride ?? replyIntent.value, 'pending': pendingOverride ?? replyPending.value,
      'submitted': replySubmitted.value,
      if ((imageOverride ?? replyImageId.value).isNotEmpty) 'attachmentId': imageOverride ?? replyImageId.value,
    }, expected: replyDiskRevision!);
    replyDiskRevision = future;
    try {
      await future;
      return true;
    } catch (error) {
      if (mounted && replyDiskKey == key && identical(replyDiskStore, store)) {
        setState(() {
          replyDiskError = error;
          replyMessage = '回复未能安全保存，请检查本机存储后重试。';
        });
      }
      return false;
    } finally {
      if (mounted) setState(() => replyDiskWrites--);
    }
  }

  Future<void> recoverReplyEdit() async {
    final api = replyApi;
    final owner = replyOwner.value;
    final token = api?.token;
    if (replyRecoveryOpen || submittingReply || !replyPending.value || replySubmitted.value ||
        api == null || owner == null || token == null || !replyStorageReady(api, owner)) {
      return;
    }
    final origin = api.origin;
    final intent = replyIntent.value;
    final body = replyBody.value.text;
    final excerpt = replyExcerpt.value;
    final imageId = replyImageId.value;
    final operation = replyOperation;
    bool current() => mounted && (ModalRoute.of(context)?.isCurrent ?? true) && identical(replyApi, api) &&
        api.token == token && api.origin == origin && _accountKey(api.user) == owner &&
        !api.accountClosedLocally(owner) && replyOwner.value == owner && replyOrigin.value == origin &&
        replyOperation == operation && replyPending.value && !replySubmitted.value &&
        replyIntent.value == intent && replyBody.value.text == body && replyExcerpt.value == excerpt &&
        replyImageId.value == imageId;
    replyRecoveryOpen = true;
    final confirmed = await _confirmPendingEdit(context, imageMustBeReselected: imageId.isNotEmpty);
    replyRecoveryOpen = false;
    if (confirmed != true || !current() || submittingReply) return;
    final nextIntent = _newReplyIntent();
    setState(() => submittingReply = true);
    final hadImage = replyImageId.value.isNotEmpty;
    final saved = await saveReplyToDisk(intentOverride: nextIntent, pendingOverride: false, imageOverride: '');
    if (!mounted) return;
    if (current() && saved) {
      setState(() {
        replyIntent.value = nextIntent;
        replyPending.value = false;
        replyImageId.value = '';
        replyMessage = hadImage ? '正文已保留；原图片需重新选择，请核对后再提交。' : '正文已保留，请核对后再提交。';
      });
    }
    if (replyOperation == operation) setState(() => submittingReply = false);
  }

  Widget guardReplyBack(Widget child) {
    final hasUnsavedReply = replyDiskError != null && replyOpen.value;
    return PopScope<void>(
      canPop: allowReplyPop || (replyDiskWrites == 0 && !hasUnsavedReply),
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop || !mounted) return;
        if (replyDiskWrites > 0) {
          ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('正在保存回复，请稍候再返回。')));
          return;
        }
        final confirmed = await showDialog<bool>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text('回复尚未保存'),
            content: const Text('离开可能丢失当前回复。你可以先复制内容或重试保存。'),
            actions: [
              TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('继续编辑')),
              TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('仍要离开')),
            ],
          ),
        );
        if (!mounted || confirmed != true) return;
        setState(() => allowReplyPop = true);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) Navigator.of(context).maybePop();
        });
      },
      child: child,
    );
  }

  void scheduleReplyDiskLoad(CommunityApi api, String owner) {
    final store = api.replyDraftStore;
    if (store == null || replyDiskScheduled) return;
    replyDiskScheduled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      replyDiskScheduled = false;
      if (!mounted || !identical(replyApi, api) || api.token == null ||
          _accountKey(api.user) != owner || replyOwner.value != owner || replyOrigin.value != api.origin) {
        return;
      }
      final key = replyStorageKey(api, owner);
      if (replyDiskKey == key && identical(replyDiskStore, store)) return;
      final epoch = ++replyDiskEpoch;
      setState(() {
        replyDiskKey = key;
        replyDiskStore = store;
        replyDiskLoading = true;
        replyDiskError = null;
        replyDiskRevision = null;
      });
      store.load(api.origin, owner, widget.topicId, widget.postNumber).then((snapshot) {
        if (!mounted || epoch != replyDiskEpoch || !identical(replyApi, api) ||
            api.token == null || _accountKey(api.user) != owner ||
            replyOwner.value != owner || replyOrigin.value != api.origin) {
          return;
        }
        final record = snapshot.data;
        if (record != null && replyOpen.value && replyIntent.value != record['intent']) {
          setState(() {
            replyDiskLoading = false;
            replyDiskError = StateError('回复草稿有冲突');
            replyMessage = '本机存在另一份回复草稿，原记录已保留。';
          });
          return;
        }
        setState(() {
          replyDiskRevision = Future.value(snapshot.revision);
          replyDiskLoading = false;
          if (record != null) replyImageId.value = record['attachmentId'] as String? ?? '';
          if (record != null && (!replyOpen.value || record['pending'] == true || record['submitted'] == true)) {
            replyDiskApplying = true;
            replyBody.value.text = record['body'] as String;
            replyDiskApplying = false;
            replyExcerpt.value = record['excerpt'] as String;
            replyIntent.value = record['intent'] as String;
            replyPending.value = record['pending'] as bool;
            replySubmitted.value = record['submitted'] as bool;
            replyOpen.value = true;
          }
        });
        if (replyOpen.value && (record == null || (record['intent'] == replyIntent.value &&
            record['pending'] != true && record['submitted'] != true))) {
          saveReplyToDisk();
        }
      }, onError: (Object error, StackTrace stack) {
        if (!mounted || epoch != replyDiskEpoch || !identical(replyApi, api) ||
            api.token == null || _accountKey(api.user) != owner) {
          return;
        }
        setState(() {
          replyDiskLoading = false;
          replyDiskError = error;
          replyMessage = '本机回复草稿无法读取，原记录已保留。';
        });
      });
    });
  }

  Future<void> discardDiskReply() async {
    final api = replyApi;
    final store = api?.replyDraftStore;
    final owner = _accountKey(api?.user);
    final token = api?.token;
    if (api == null || store == null || owner == null || token == null) return;
    final intent = replyIntent.value;
    final body = replyBody.value.text;
    final epoch = replyDiskEpoch;
    try {
      final fingerprint = await store.fingerprint(api.origin, owner, widget.topicId, widget.postNumber);
      if (!mounted || fingerprint == null || !identical(replyApi, api) ||
          api.token != token || _accountKey(api.user) != owner || replyDiskEpoch != epoch) {
        return;
      }
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('清除此楼的本机回复？'),
          content: const Text('清除后无法恢复这份本机记录；如回复已提交，请先确认服务器上的结果。'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
            TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认清除')),
          ],
        ),
      );
      if (!mounted || confirmed != true || !identical(replyApi, api) || api.token != token ||
          _accountKey(api.user) != owner || replyDiskEpoch != epoch || replyIntent.value != intent ||
          replyBody.value.text != body) {
        return;
      }
      final removed = await store.discard(api.origin, owner, widget.topicId, widget.postNumber,
          expected: Future.value(fingerprint));
      if (!mounted || !identical(replyApi, api) || api.token != token ||
          _accountKey(api.user) != owner || replyDiskEpoch != epoch) {
        return;
      }
      setState(() {
        if (removed) {
          replyDiskKey = null;
          replyDiskError = null;
          replyMessage = '本机记录已清除，正在重新读取。';
        } else {
          replyMessage = '本机记录已变化，请重新检查后再清除。';
        }
      });
    } catch (_) {
      if (mounted && identical(replyApi, api) && api.token == token && _accountKey(api.user) == owner) {
        setState(() => replyMessage = '本机回复记录未能清除，请检查应用存储。');
      }
    }
  }

  List<Map<String, dynamic>>? readReplyDrafts() {
    try {
      final data = jsonDecode(savedReplyDrafts.value);
      if (data is! List || data.any((item) => item is! Map<String, dynamic>)) return null;
      final records = data.cast<Map<String, dynamic>>();
      for (final record in records) {
        if (record['owner'] is! String ||
            (record['origin'] != null && record['origin'] is! String) ||
            record['body'] is! String || record['excerpt'] is! String ||
            record['intent'] is! String || record['pending'] is! bool ||
            record['submitted'] is! bool || (record['attachmentId'] != null &&
              (record['attachmentId'] is! String || !RegExp(r'^img-[0-9a-f]{32}$').hasMatch(record['attachmentId'] as String)))) {
          return null;
        }
      }
      return records;
    } catch (_) {
      return null;
    }
  }

  bool syncReplyDraft(CommunityApi? api) {
    final owner = api?.token == null ? null : _accountKey(api?.user);
    final origin = owner == null ? null : api!.origin;
    if (owner == replyOwner.value && origin == replyOrigin.value) return true;
    final records = readReplyDrafts();
    if (records == null) return false;
    if (replyOpen.value && replyOwner.value == null) return false;
    if (replyOpen.value && replyOwner.value != null) {
      if (records.any((record) => record['owner'] == replyOwner.value && record['origin'] == replyOrigin.value)) {
        return false;
      }
      records.add({
        'owner': replyOwner.value, 'origin': replyOrigin.value,
        'body': replyBody.value.text, 'excerpt': replyExcerpt.value,
        'intent': replyIntent.value, 'pending': replyPending.value,
        'submitted': replySubmitted.value,
        if (replyImageId.value.isNotEmpty) 'attachmentId': replyImageId.value,
      });
    }
    final index = owner == null ? -1 : records.indexWhere(
      (record) => record['owner'] == owner && record['origin'] == origin,
    );
    final record = index < 0 ? null : records.removeAt(index);
    replyOperation++;
    replyImageOperation++;
    replyImageBusy = false;
    replyImageBytes = null;
    replyImageUploadIntent = null;
    replyImageMessage = '';
    submittingReply = false;
    replyDiskApplying = true;
    replyBody.value.text = record?['body'] as String? ?? '';
    replyDiskApplying = false;
    replyExcerpt.value = record?['excerpt'] as String? ?? '';
    replyImageId.value = record?['attachmentId'] as String? ?? '';
    replyIntent.value = record?['intent'] as String? ?? _newReplyIntent();
    replyOwner.value = owner;
    replyOrigin.value = origin;
    replyOpen.value = record != null;
    replyPending.value = record?['pending'] == true;
    replySubmitted.value = record?['submitted'] == true;
    savedReplyDrafts.value = jsonEncode(records);
    replyMessage = owner == null && api != null ? '登录已失效，请重新登录后恢复回复草稿。' : '';
    return true;
  }

  void scheduleReplySync() {
    if (replySyncScheduled || replySyncError) return;
    replySyncScheduled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      replySyncScheduled = false;
      if (!mounted) return;
      setState(() {
        replySyncError = !syncReplyDraft(replyApi);
        if (replySyncError) replyMessage = '本机回复草稿记录无法读取，原记录已保留。';
      });
    });
  }

  Future<void> restoreLegacyReply() async {
    final api = replyApi;
    final owner = _accountKey(api?.user);
    final token = api?.token;
    final snapshot = savedReplyDrafts.value;
    if (api == null || owner == null || token == null) return;
    if (!replyStorageReady(api, owner)) {
      setState(() => replyMessage = '请等待本机回复读取完成，或先解决存储错误。');
      return;
    }
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('恢复旧版回复？'),
        content: const Text('旧版未记录服务地址。请确认当前账号和服务就是原来的归属。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认恢复')),
        ],
      ),
    );
    if (!mounted || confirmed != true || !identical(replyApi, api) ||
        api.token != token || _accountKey(api.user) != owner || savedReplyDrafts.value != snapshot ||
        !replyStorageReady(api, owner)) {
      return;
    }
    final records = readReplyDrafts();
    if (records == null) return;
    final index = records.indexWhere((record) => record['owner'] == owner && record['origin'] == null);
    if (index < 0) return;
    if (replyOpen.value || records.any((record) => record['owner'] == owner && record['origin'] == api.origin)) {
      setState(() => replyMessage = '当前已有回复草稿，请先处理当前草稿。');
      return;
    }
    setState(() {
      records[index] = {...records[index], 'origin': api.origin};
      savedReplyDrafts.value = jsonEncode(records);
      replyOwner.value = null;
      replyOrigin.value = null;
      replySyncError = !syncReplyDraft(api);
      replyMessage = replySyncError ? '本机回复草稿记录无法读取，原记录已保留。' : '旧版回复已恢复。';
    });
    if (!replySyncError) saveReplyToDisk();
  }

  Future<void> discardSavedReplies() async {
    final api = replyApi;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    final snapshot = savedReplyDrafts.value;
    final activeIntent = replyIntent.value;
    final activeBody = replyBody.value.text;
    final operation = replyOperation;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('清除本机待恢复回复？'),
        content: const Text('所有待恢复的回复草稿都会被清除，清除后无法恢复。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认清除')),
        ],
      ),
    );
    if (!mounted || confirmed != true || !identical(replyApi, api) ||
        api?.token != token || _accountKey(api?.user) != owner ||
        savedReplyDrafts.value != snapshot || replyIntent.value != activeIntent ||
        replyBody.value.text != activeBody || replyOperation != operation) {
      return;
    }
    setState(() {
      savedReplyDrafts.value = '[]';
      replySyncError = !syncReplyDraft(api);
      replyMessage = replySyncError ? '本机回复草稿记录无法读取，原记录已保留。' : '本机待恢复回复已清除。';
    });
  }

  void startReply(Map<String, dynamic> target) {
    final api = replyApi;
    final owner = _accountKey(api?.user);
    if (api?.token == null || owner == null) {
      setState(() => replyMessage = '请先登录。');
      return;
    }
    if (api!.accountClosedLocally(owner)) {
      setState(() => replyMessage = '账号已注销，请重新验证登录状态。');
      return;
    }
    if (!syncReplyDraft(api)) {
      setState(() {
        replySyncError = true;
        replyMessage = '本机回复草稿记录无法读取，原记录已保留。';
      });
      return;
    }
    if (!replyStorageReady(api, owner)) {
      setState(() => replyMessage = '请等待本机回复读取完成，或先解决存储错误。');
      return;
    }
    replySyncError = false;
    if (replyPending.value) {
      setState(() => replyMessage = '请先确认上一次回复的结果。');
      return;
    }
    if (replyOpen.value && !replySubmitted.value && replyOwner.value == owner) {
      setState(() => replyMessage = '请继续编辑当前回复。');
      return;
    }
    final source = target['sourceMarkdown'] as String? ?? '';
    setState(() {
      replyDiskApplying = true;
      replyBody.value.clear();
      replyDiskApplying = false;
      replyExcerpt.value = source.length > 80 ? source.substring(0, 80) : source;
      replyImageId.value = '';
      replyImageBytes = null;
      replyImageUploadIntent = null;
      replyImageMessage = '';
      replyIntent.value = _newReplyIntent();
      replyOwner.value = owner;
      replyOrigin.value = api.origin;
      replyOpen.value = true;
      replySubmitted.value = false;
      replyMessage = '';
    });
    saveReplyToDisk();
  }

  Future<void> selectReplyImage({bool retry = false}) async {
    final api = replyApi;
    final token = api?.token;
    final owner = replyOwner.value;
    if (api == null || token == null || owner == null || replyImageBusy || submittingReply ||
        replyPending.value || replySubmitted.value || !replyOpen.value || !replyStorageReady(api, owner) ||
        api.accountClosedLocally(owner) || _accountKey(api.user) != owner || api.origin != replyOrigin.value ||
        replyImageId.value.isNotEmpty) {
      return;
    }
    final intent = replyIntent.value;
    final operation = ++replyImageOperation;
    bool current() => mounted && (ModalRoute.of(context)?.isCurrent ?? true) && identical(replyApi, api) &&
      replyImageOperation == operation && api.token == token && _accountKey(api.user) == owner &&
      !api.accountClosedLocally(owner) && replyOwner.value == owner && replyOrigin.value == api.origin &&
      replyIntent.value == intent && replyOpen.value && !replyPending.value && !replySubmitted.value;
    setState(() { replyImageBusy = true; replyImageMessage = retry ? '正在重试图片上传…' : '请选择 PNG 图片。'; });
    try {
      if (!retry) {
        final selected = await api.pickReplyImage();
        if (!current()) return;
        if (selected == null) {
          setState(() => replyImageMessage = '已取消选择，回复内容已保留。');
          return;
        }
        replyImageBytes = Uint8List.fromList(selected);
        replyImageUploadIntent = _newReplyIntent().replaceFirst('app-reply-', 'app-image-');
      }
      final bytes = replyImageBytes;
      final uploadIntent = replyImageUploadIntent;
      if (bytes == null || uploadIntent == null || !current()) return;
      setState(() => replyImageMessage = '正在上传图片…');
      final uploaded = await api.stageReplyImage(bytes: bytes, intentId: uploadIntent, tokenSnapshot: token);
      if (!current()) return;
      setState(() {
        replyImageId.value = uploaded['attachmentId'] as String;
        replyImageBytes = null;
        replyImageUploadIntent = null;
        replyImageMessage = '';
      });
      await saveReplyToDisk();
    } on ApiException catch (error) {
      if (current()) setState(() => replyImageMessage = error.message);
    } catch (_) {
      if (current()) setState(() => replyImageMessage = '图片上传结果尚未确认，请重试或取消添加。');
    } finally {
      if (mounted && replyImageOperation == operation) setState(() => replyImageBusy = false);
    }
  }

  Future<void> removeReplyImage() async {
    final api = replyApi;
    final token = api?.token;
    final owner = replyOwner.value;
    final imageId = replyImageId.value;
    if (api == null || token == null || owner == null || imageId.isEmpty || replyImageBusy ||
        submittingReply || replyPending.value || replySubmitted.value || !replyStorageReady(api, owner) ||
        api.accountClosedLocally(owner) || _accountKey(api.user) != owner || api.origin != replyOrigin.value) {
      return;
    }
    final operation = ++replyImageOperation;
    bool current() => mounted && identical(replyApi, api) && replyImageOperation == operation &&
      api.token == token && _accountKey(api.user) == owner && replyOwner.value == owner &&
      replyOrigin.value == api.origin && replyImageId.value == imageId && !replyPending.value && !replySubmitted.value;
    setState(() { replyImageBusy = true; replyImageMessage = '正在移除图片…'; });
    try {
      try {
        final result = await api.discardReplyImage(imageId, token);
        if (result['removed'] != true) throw const FormatException('removal not confirmed');
      } on ApiException catch (error) {
        if (error.status != 404) rethrow;
      }
      if (!current()) return;
      setState(() { replyImageId.value = ''; replyImageMessage = '图片已移除。'; });
      await saveReplyToDisk();
    } on ApiException catch (error) {
      if (current()) setState(() => replyImageMessage = error.message);
    } catch (_) {
      if (current()) setState(() => replyImageMessage = '图片移除结果尚未确认，请重试。');
    } finally {
      if (mounted && replyImageOperation == operation) setState(() => replyImageBusy = false);
    }
  }

  Future<void> submitReply() async {
    final api = replyApi;
    if (submittingReply || replySubmitted.value || replyImageBusy) return;
    if (replyImageBytes != null && replyImageId.value.isEmpty) {
      setState(() => replyImageMessage = '请先重试图片上传，或选择不添加图片。');
      return;
    }
    if (api?.token == null || _accountKey(api?.user) != replyOwner.value || api?.origin != replyOrigin.value ||
        api!.accountClosedLocally(replyOwner.value)) {
      setState(() => replyMessage = '请使用原账号登录后继续。');
      return;
    }
    if (!replyStorageReady(api, replyOwner.value)) {
      setState(() => replyMessage = '请等待本机回复读取完成，或先解决存储错误。');
      return;
    }
    final text = replyBody.value.text.trim();
    if (text.isEmpty) {
      setState(() => replyMessage = '请填写回复内容。');
      return;
    }
    final requestToken = api.token;
    final requestOwner = replyOwner.value;
    final requestOrigin = replyOrigin.value;
    final requestIntent = replyIntent.value;
    final requestExcerpt = replyExcerpt.value;
    final requestImageId = replyImageId.value;
    final operation = ++replyOperation;
    bool current() => mounted && identical(replyApi, api) && replyOperation == operation &&
        api.token == requestToken && _accountKey(api.user) == requestOwner && !api.accountClosedLocally(requestOwner) &&
        replyOwner.value == requestOwner && replyOrigin.value == requestOrigin &&
        replyIntent.value == requestIntent && replyImageId.value == requestImageId;
    final recovering = replyPending.value;
    var checkingStatus = recovering;
    setState(() {
      submittingReply = true;
      replyPending.value = true;
      replyMessage = '正在提交回复…';
    });
    final saved = await saveReplyToDisk();
    if (!current()) {
      if (mounted && replyOperation == operation) setState(() => submittingReply = false);
      return;
    }
    if (!saved) {
      setState(() {
        replyPending.value = recovering;
        submittingReply = false;
        replyMessage = '回复未能安全保存，请检查本机存储后重试。';
      });
      return;
    }
    try {
      Map<String, dynamic>? result;
      if (recovering) {
        final status = await api.submissionStatus(kind: 'reply', intentId: requestIntent);
        checkingStatus = false;
        if (!current()) return;
        if (status['found'] == true) {
          result = status;
        } else if (status['found'] != false) {
          throw const FormatException('回复状态无法识别。');
        }
      }
      result ??= await api.quoteFloor(
        topicId: widget.topicId,
        postNumber: widget.postNumber,
        excerpt: requestExcerpt,
        sourceMarkdown: text,
        intentId: requestIntent,
        attachmentId: requestImageId.isEmpty ? null : requestImageId,
      );
      if (!current()) return;
      if (result['topicId'] != widget.topicId) {
        throw const FormatException('回复回执的主题不一致。');
      }
      setState(() {
        replyPending.value = false;
        replySubmitted.value = true;
        replyMessage = result!['state'] == 'pending'
            ? '回复已提交，等待审核。'
            : '回复已发布：第 ${result['postNumber']} 楼。';
      });
      saveReplyToDisk();
    } on ApiException catch (error) {
      if (!current()) return;
      setState(() {
        if (!checkingStatus && error.status >= 400 && error.status < 500 && error.status != 409) {
          replyPending.value = false;
        }
        replyMessage = error.message;
      });
      saveReplyToDisk();
    } catch (_) {
      if (current()) setState(() => replyMessage = '回复结果尚未确认，请保持内容不变后重试。');
    } finally {
      if (mounted && replyOperation == operation) setState(() => submittingReply = false);
    }
  }

  @override
  void didUpdateWidget(covariant DiscussionPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.api, widget.api)) {
      bindSession(replyApi);
      requestEpoch++;
      replySyncError = false;
      reload();
    }
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    discussion = widget.api == null
        ? widget.bundle.discussion(widget.topicId)
        : null;
    reload();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    bindSession(replyApi);
    final route = ModalRoute.of(context);
    if (route != observedRoute) {
      _communityRouteObserver.unsubscribe(this);
      observedRoute = route;
      if (route != null) _communityRouteObserver.subscribe(this, route);
    }
  }

  @override
  void didPushNext() {
    requestEpoch++;
  }

  @override
  void didPopNext() {
    reload();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.hidden) {
      requestEpoch++;
    } else if (state == AppLifecycleState.resumed && observedRoute?.isCurrent == true) {
      reload();
    }
  }

  Future<void> reload() async {
    final api = widget.api;
    if (api == null) return;
    final epoch = ++requestEpoch;
    setState(() {
      loading = true;
      error = null;
      discussion = null;
      likeReadSequence++;
      myLiked = null;
      likeStatus = 'idle';
      likeOwner = null;
      likeToken = null;
      likeOrigin = null;
      attachmentOperation++;
      attachmentBusy = false;
      attachmentMessage = '';
    });
    try {
      final body = await api.getPublic(
        '/api/v1/discussions/${widget.topicId}?postNumber=${widget.postNumber}',
      );
      if (!mounted || epoch != requestEpoch) return;
      setState(() {
        discussion = body;
        loading = false;
      });
      unawaited(refreshMyLike());
    } on ApiException catch (exc) {
      if (!mounted || epoch != requestEpoch) return;
      setState(() {
        loading = false;
        error = exc.message;
      });
    } catch (_) {
      if (!mounted || epoch != requestEpoch) return;
      setState(() {
        loading = false;
        error = '讨论暂时不能读取，请重试。';
      });
    }
  }

  Future<void> refreshMyLike() async {
    final api = replyApi;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    final epoch = requestEpoch;
    final sequence = ++likeReadSequence;
    if (api == null || token == null || owner == null) {
      if (mounted) setState(() { myLiked = null; likeStatus = 'idle'; likeOwner = null; likeToken = null; likeOrigin = null; });
      return;
    }
    final server = api.origin;
    bool current() => mounted && epoch == requestEpoch && likeReadSequence == sequence &&
        identical(replyApi, api) && api.token == token && _accountKey(api.user) == owner && api.origin == server;
    if (likeBusy) {
      setState(() { myLiked = null; likeStatus = 'unavailable'; likeOwner = null; likeToken = null; likeOrigin = null; });
      return;
    }
    setState(() { myLiked = null; likeStatus = 'loading'; likeOwner = null; likeToken = null; likeOrigin = null; });
    try {
      final result = await api.getMyDiscussionLikes(widget.topicId);
      if (!current()) {
        if (mounted && epoch == requestEpoch && likeReadSequence == sequence) {
          setState(() { myLiked = null; likeStatus = 'unavailable'; });
        }
        return;
      }
      final ids = result['likedPostNumbers'];
      if (result['topicId'] != widget.topicId || ids is! List ||
          ids.any((item) => item is! int || item < 1) || ids.toSet().length != ids.length) {
        setState(() { myLiked = null; likeStatus = 'unavailable'; });
        return;
      }
      setState(() {
        myLiked = ids.contains(widget.postNumber);
        likeStatus = 'ready';
        likeOwner = owner;
        likeToken = token;
        likeOrigin = server;
      });
    } catch (_) {
      if (current()) setState(() { myLiked = null; likeStatus = 'unavailable'; });
    }
  }

  Future<void> setFloorLike(bool desired) async {
    if (likeBusy || loading) return;
    final api = replyApi;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    if (api == null || token == null || owner == null) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('请先登录。')));
      return;
    }
    final server = api.origin;
    final epoch = requestEpoch;
    bool current() => mounted && epoch == requestEpoch && identical(replyApi, api) &&
        api.token == token && _accountKey(api.user) == owner && api.origin == server;
    var refreshStatus = false;
    setState(() { likeBusy = true; likeReadSequence++; myLiked = null; likeStatus = 'loading'; likeOwner = null; likeToken = null; likeOrigin = null; });
    try {
      final result = await api.likeFloor(topicId: widget.topicId, postNumber: widget.postNumber, desired: desired);
      if (!mounted || !current()) return;
      final count = result['likeCount'];
      if (result['liked'] != desired || count is! int || count < 0) {
        setState(() => likeStatus = 'unavailable');
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('操作结果无法核对，请重试相同操作。')));
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('${desired ? '已赞同' : '已取消赞同'}第 ${widget.postNumber} 楼，当前赞同 $count。')));
      refreshStatus = true;
      await reload();
    } on ApiException catch (error) {
      if (mounted && current()) {
        setState(() => likeStatus = 'unavailable');
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(
          error.status == 0 || error.status >= 500 ? '操作结果未确认，请重试相同操作。' : error.message)));
      }
    } catch (_) {
      if (mounted && current()) {
        setState(() => likeStatus = 'unavailable');
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('操作结果未确认，请重试相同操作。')));
      }
    } finally {
      if (mounted) {
        setState(() => likeBusy = false);
        if (refreshStatus && identical(replyApi, api) && api.token == token && _accountKey(api.user) == owner && api.origin == server && discussion != null) {
          unawaited(refreshMyLike());
        }
      }
    }
  }

  void showAttachmentError(String message) {
    setState(() => attachmentMessage = message);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> openAttachment(int postNumber, PublicAttachment attachment) async {
    if (attachmentBusy || loading) return;
    final api = widget.api;
    if (api == null) {
      showAttachmentError('离线演示不含附件文件，请连接网站后查看。');
      return;
    }
    final operation = ++attachmentOperation;
    final epoch = requestEpoch;
    bool current() => mounted && operation == attachmentOperation && epoch == requestEpoch &&
        identical(widget.api, api) && (observedRoute == null || observedRoute!.isCurrent);
    setState(() { attachmentBusy = true; attachmentMessage = '正在核对附件…'; });
    try {
      final fresh = await api.getPublic('/api/v1/discussions/${widget.topicId}?postNumber=$postNumber');
      if (!current()) return;
      final topic = fresh['topic'];
      final posts = fresh['posts'];
      if (topic is! Map || topic['id'] != widget.topicId || fresh['targetState'] != 'visible' ||
          fresh['targetPostNumber'] != postNumber || posts is! List) {
        showAttachmentError('附件已撤下或无法核对，请刷新后重试。');
        return;
      }
      final matchingPosts = posts.whereType<Map>().where((post) =>
          post['topicId'] == widget.topicId && post['postNumber'] == postNumber);
      final currentAttachments = matchingPosts.isEmpty ? <PublicAttachment>[] : publicAttachments(matchingPosts.first['attachments']);
      if (!currentAttachments.any((item) => item.id == attachment.id &&
          item.mediaType == attachment.mediaType && item.path == attachment.path)) {
        showAttachmentError('附件已撤下或不可用，请刷新后重试。');
        return;
      }
      final bytes = await api.getPublicAttachment(attachment.path, attachment.mediaType);
      if (!current()) return;
      if (attachment.mediaType == 'image/png') {
        setState(() { attachmentBusy = false; attachmentMessage = ''; });
        if (!mounted) return;
        await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => Scaffold(
          appBar: AppBar(title: Text(attachment.name)),
          body: Center(child: InteractiveViewer(child: Image.memory(bytes,
            key: const Key('attachment-preview-image'),
            errorBuilder: (_, error, stack) => const Text('图片无法预览，请返回讨论。')))),
        )));
      } else {
        await const MethodChannel('community/attachments').invokeMethod<void>('openPublicPdf', {'bytes': bytes});
        if (current()) setState(() => attachmentMessage = '已请求打开 PDF，返回后可继续阅读。');
      }
    } catch (_) {
      if (current()) showAttachmentError('附件无法打开，请检查网络或查看器后重试。');
    } finally {
      if (mounted && operation == attachmentOperation) setState(() => attachmentBusy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = replyApi;
    final owner = api?.token == null ? null : _accountKey(api?.user);
    final origin = owner == null ? null : api!.origin;
    final replyMatches = owner != null && owner == replyOwner.value && origin == replyOrigin.value &&
        !api!.accountClosedLocally(owner);
    if (owner != replyOwner.value || origin != replyOrigin.value) scheduleReplySync();
    if (replyMatches && api.replyDraftStore != null &&
        (replyDiskKey != replyStorageKey(api, owner) || !identical(replyDiskStore, api.replyDraftStore))) {
      scheduleReplyDiskLoad(api, owner);
    }
    final storageReady = replyStorageReady(api, owner);
    final hasLegacyReply = owner != null && (readReplyDrafts()?.any(
      (record) => record['owner'] == owner && record['origin'] == null,
    ) ?? false);
    final data = discussion;
    if (data == null) {
      return guardReplyBack(Scaffold(
        appBar: AppBar(title: Text('讨论 ${widget.topicId}')),
        body: Center(
          child: Text(loading ? '正在读取网站讨论…' : error ?? '这个讨论已经撤下或不存在。'),
        ),
      ));
    }
    final posts = (data['posts'] as List).cast<Map<String, dynamic>>();
    final target = posts
        .cast<Map<String, dynamic>?>()
        .where((post) => post!['postNumber'] == widget.postNumber)
        .firstOrNull;
    final targetState = data['targetState'] as String?;
    final problemUids = (data['problemUids'] as List? ?? const [])
        .cast<String>();
    final title = data['topic'] is Map
        ? (data['topic'] as Map<String, dynamic>)['title'] as String? ?? '讨论'
        : '讨论';
    final kindLabel = _topicKindLabel(data['topic'] is Map ? (data['topic'] as Map)['topicKind'] : null);
    return guardReplyBack(Scaffold(
      appBar: AppBar(title: Text(title)),
      body: ListView(
        restorationId: 'discussion-${widget.topicId}-${widget.postNumber}',
        children: [
          if (loading) const ListTile(title: Text('正在读取网站讨论…')),
          if (error != null) ListTile(title: Text(error!)),
          if (!loading && error == null && targetState != 'withdrawn' && kindLabel.isNotEmpty)
            ListTile(key: const Key('discussion-topic-kind'), title: Text(kindLabel)),
          if (attachmentMessage.isNotEmpty) ListTile(title: Text(attachmentMessage)),
          if (target != null && widget.postNumber > 1)
            ListTile(
              key: Key('post-${widget.postNumber}'),
              title: Text('定位：第 ${widget.postNumber} 楼（正文可滚动）'),
              subtitle: SizedBox(
                height: 120,
                child: SingleChildScrollView(
                  child: _FloorBody(
                    text: (target['sourceMarkdown'] as String?) ?? '',
                    blocks: target['blocks'] is List ? target['blocks'] as List : null,
                    topicId: widget.topicId,
                    postNumber: target['postNumber'] as int?,
                  ),
                ),
              ),
            ),
          if (target != null)
            ListTile(
              key: const Key('quote-floor'),
              title: Text('对第 ${widget.postNumber} 楼提出质疑'),
              onTap: () => startReply(target),
            ),
          if ((!replyOpen.value || !replyMatches) && replyMessage.isNotEmpty)
            ListTile(title: Text(replyMessage)),
          if (replyMatches && !storageReady && replyDiskError == null)
            const ListTile(title: Text('正在读取本机回复草稿…')),
          if (replyMatches && replyDiskError != null)
            ListTile(
              title: Text(replyMessage.isEmpty ? '本机回复草稿无法读取，原记录已保留。' : replyMessage),
              trailing: TextButton(
                onPressed: () {
                  setState(() {
                    replyDiskKey = null;
                    replyDiskError = null;
                  });
                },
                child: const Text('重试'),
              ),
            ),
          if (replyMatches && replyDiskError != null)
            ListTile(
              key: const Key('discard-disk-reply'),
              title: const Text('清除此楼的本机回复记录'),
              onTap: discardDiskReply,
            ),
          if (replySyncError)
            ListTile(
              key: const Key('discard-saved-replies'),
              title: const Text('清除本机待恢复回复'),
              onTap: discardSavedReplies,
            ),
          if (hasLegacyReply)
            ListTile(
              key: const Key('restore-legacy-reply'),
              title: const Text('恢复旧版待确认回复'),
              onTap: restoreLegacyReply,
            ),
          if (replyOpen.value && replyMatches && (storageReady || replyDiskError != null)) ...[
            ListTile(title: Text('引用第 ${widget.postNumber} 楼'), subtitle: Text(replyExcerpt.value)),
            TextField(
              key: const Key('quote-body'),
              controller: replyBody.value,
              enabled: !submittingReply && !replyPending.value && !replySubmitted.value,
              readOnly: !storageReady,
              maxLines: 5,
              decoration: const InputDecoration(labelText: '回复内容'),
            ),
            if (replyApi?.canPickReplyImage == true && replyImageId.value.isEmpty && replyImageBytes == null)
              ListTile(key: const Key('pick-reply-image'), title: const Text('选择 PNG 图片（最大 2 MB）'),
                onTap: !storageReady || replyImageBusy || submittingReply || replyPending.value || replySubmitted.value
                  ? null : selectReplyImage),
            if (replyImageId.value.isNotEmpty) ...[
              const ListTile(title: Text('图片已准备好，随回复一起提交。')),
              ListTile(key: const Key('remove-reply-image'), title: const Text('移除图片'),
                onTap: !storageReady || replyImageBusy || submittingReply || replyPending.value || replySubmitted.value
                  ? null : removeReplyImage),
            ],
            if (replyImageBytes != null && replyImageId.value.isEmpty) ...[
              ListTile(key: const Key('retry-reply-image'), title: const Text('重试图片上传'),
                onTap: replyImageBusy ? null : () => selectReplyImage(retry: true)),
              ListTile(key: const Key('cancel-reply-image'), title: const Text('不添加图片'),
                onTap: replyImageBusy ? null : () => setState(() {
                  replyImageBytes = null;
                  replyImageUploadIntent = null;
                  replyImageMessage = '已取消添加图片，回复内容已保留。';
                })),
            ],
            if (replyImageMessage.isNotEmpty) ListTile(title: Text(replyImageMessage)),
            _ContentPreview(controller: replyBody.value, api: widget.api, name: 'reply'),
            ListTile(
              key: const Key('submit-quote'),
              title: Text(submittingReply ? '提交中…' : replySubmitted.value ? '已提交' : replyPending.value ? '确认 / 重试回复' : '提交回复'),
              onTap: !storageReady || submittingReply || replySubmitted.value ? null : submitReply,
            ),
            if (replyPending.value)
              ListTile(
                key: const Key('recover-reply-edit'),
                title: const Text('已核对，继续编辑'),
                onTap: storageReady && !submittingReply ? recoverReplyEdit : null,
              ),
            if (replyMessage.isNotEmpty) ListTile(title: Text(replyMessage)),
          ],
          if (target != null && targetState != 'withdrawn' && targetState != 'missing')
          for (final uid in problemUids)
            ListTile(
              key: Key(uid == 'Q-A' ? 'open-problem' : 'open-problem-$uid'),
              title: Text('相关问题 $uid'),
              onTap: () => openProblem(
                context,
                widget.bundle,
                uid: uid,
                returnTopicId: widget.topicId,
                returnPostNumber: widget.postNumber,
                api: widget.api,
              ),
            ),
          if (target != null)
            ListTile(
              key: const Key('like-floor'),
              title: Text('赞同第 ${widget.postNumber} 楼'),
              subtitle: Text('当前赞同 ${target['likeCount'] ?? 0}'
                  '${likeStatus == 'ready' && likeOwner == _accountKey(replyApi?.user) && likeToken == replyApi?.token && likeOrigin == replyApi?.origin ? (myLiked == true ? ' · 你已赞同' : ' · 你尚未赞同') : likeStatus == 'unavailable' ? ' · 赞同状态暂不可用' : ''}'),
              onTap: likeBusy ? null : () => setFloorLike(true),
              trailing: TextButton(
                key: const Key('unlike-floor'),
                onPressed: likeBusy ? null : () => setFloorLike(false),
                child: const Text('取消赞同'),
              ),
            ),
          if (target != null)
            ListTile(
              key: const Key('report-floor'),
              title: Text('举报第 ${widget.postNumber} 楼'),
              subtitle: const Text('举报进入站务队列，不改变风评。'),
              onTap: () =>
                  _reportFloor(context, widget.topicId, widget.postNumber),
            ),
          if (target != null && targetState == 'visible' && api?.token != null &&
              target['author'] is Map && (target['author'] as Map)['handle'] == api?.user?['handle'] &&
              target['version'] is int && (target['version'] as int) > 0)
            ListTile(
              key: const Key('correct-floor'), title: const Text('更正这一楼'),
              onTap: () => _pushRestorableRoute(context, {'type': 'correction', 'topicId': widget.topicId, 'postNumber': widget.postNumber}),
            ),
          if (target != null && target['author'] is Map)
            ListTile(
              key: const Key('block-author'),
              title: Text('屏蔽作者 ${(target['author'] as Map)['nickname']}'),
              subtitle: const Text('只从你的个人流移除这位作者，公开页仍可阅读。'),
              onTap: () => _blockAuthor(
                context,
                (target['author'] as Map)['handle'] as String,
              ),
            ),
          if (target == null)
            ListTile(
              title: Text(
                targetState == 'withdrawn'
                    ? '这一楼已经撤下。'
                    : '没有第 ${widget.postNumber} 楼。',
              ),
            ),
          for (final post in posts) ...[
            ListTile(
              key: Key(post['postNumber'] == widget.postNumber && widget.postNumber > 1
                  ? 'thread-post-${post['postNumber']}'
                  : 'post-${post['postNumber']}'),
              title: Text(
                '第 ${post['postNumber']} 楼 · 赞同 ${post['likeCount'] ?? 0}',
              ),
              trailing: post['author'] is Map && _validPublicHandle((post['author'] as Map)['handle'])
                  ? IconButton(
                      key: Key('author-profile-${post['postNumber']}'),
                      tooltip: '查看作者资料',
                      icon: const Icon(Icons.person_outline),
                      onPressed: () => _openPublicProfile(context, (post['author'] as Map)['handle'] as String),
                    )
                  : null,
              subtitle: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (post['correctionCount'] is int && (post['correctionCount'] as int) > 0)
                    Text('已更正 ${post['correctionCount']} 次'),
                  if (post['quoteRef'] is Map)
                    _QuoteReference(
                      reference: post['quoteRef'] as Map,
                      postNumber: post['postNumber'] as int,
                      onOpen: (topic, floor) => openDiscussion(context, widget.bundle, topic, floor, api: widget.api),
                    ),
                  _FloorBody(
                    text: (post['sourceMarkdown'] as String?) ?? '',
                    blocks: post['blocks'] is List ? post['blocks'] as List : null,
                    topicId: widget.topicId,
                    postNumber: post['postNumber'] as int?,
                  ),
                ],
              ),
            ),
            for (final attachment in publicAttachments(post['attachments']))
              ListTile(
                key: Key('attachment-${attachment.id}'),
                title: Text('查看附件：${attachment.name}'),
                subtitle: Text(attachmentBusy ? '正在核对附件…' : '第 ${post['postNumber']} 楼'),
                leading: Icon(attachment.mediaType == 'image/png' ? Icons.image_outlined : Icons.picture_as_pdf_outlined),
                onTap: attachmentBusy ? null : () => openAttachment(post['postNumber'] as int, attachment),
              ),
          ],
        ],
      ),
    ));
  }
}

class _QuoteReference extends StatelessWidget {
  const _QuoteReference({required this.reference, required this.postNumber, required this.onOpen});

  final Map reference;
  final int postNumber;
  final void Function(int, int) onOpen;

  @override
  Widget build(BuildContext context) {
    final topic = reference['topicId'];
    final floor = reference['postNumber'];
    final visible = reference['state'] == 'visible' && topic is int && topic > 0 &&
        topic <= 9007199254740991 && floor is int && floor > 0 && floor <= 9007199254740991;
    if (!visible) {
      return Text('引用来源已撤下或不可用', key: Key('quote-unavailable-$postNumber'));
    }
    final excerpt = reference['excerpt'];
    return InkWell(
      key: Key('quote-$postNumber'),
      onTap: () => onOpen(topic, floor),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('引用讨论 $topic 第 $floor 楼 · 查看原楼',
              style: TextStyle(color: Theme.of(context).colorScheme.primary)),
          if (reference['sourceChanged'] == true) const Text('原楼内容已变化，请查看原楼')
          else if (reference['sourceUnverified'] == true) const Text('原引用版本无法核对，请查看原楼')
          else if (excerpt is String && excerpt.isNotEmpty) Text(excerpt),
        ]),
      ),
    );
  }
}

Map<String, Object?>? _contentLinkTarget(Object? value) {
  if (value is! String) return null;
  final entity = RegExp(r'^/(problems|sources|news)/([A-Za-z0-9][A-Za-z0-9_-]{0,79})$').firstMatch(value);
  if (entity != null) {
    final id = entity.group(2)!;
    return switch (entity.group(1)) {
      'problems' => {'type': 'problem', 'uid': id},
      'sources' => {'type': 'source', 'sourceId': id},
      'news' => {'type': 'news', 'slug': id},
      _ => null,
    };
  }
  final floor = RegExp(r'^/discussions/([1-9]\d{0,15})(?:\?postNumber=([1-9]\d{0,15}))?(?:#post-([1-9]\d{0,15}))?$').firstMatch(value);
  if (floor != null) {
    if (floor.group(2) != null && floor.group(3) != null && floor.group(2) != floor.group(3)) return null;
    final topicId = int.tryParse(floor.group(1)!);
    final postNumber = int.tryParse(floor.group(2) ?? floor.group(3) ?? '1');
    if (topicId == null || postNumber == null || topicId > 9007199254740991 || postNumber > 9007199254740991) return null;
    return {'type': 'discussion', 'topicId': topicId, 'postNumber': postNumber};
  }
  if (RegExp(r'^https://[a-z0-9.-]+(?::[0-9]{1,5})?(?:[/?#][^\s\\]*)?$', caseSensitive: false).hasMatch(value)) {
    return {'type': 'copy', 'href': value};
  }
  return null;
}

class _ContentPreview extends StatefulWidget {
  const _ContentPreview({required this.controller, required this.api, required this.name});
  final TextEditingController controller;
  final CommunityApi? api;
  final String name;

  @override
  State<_ContentPreview> createState() => _ContentPreviewState();
}

class _ContentPreviewState extends State<_ContentPreview> {
  int sequence = 0;
  bool loading = false;
  String? source;
  List<dynamic>? blocks;
  String? previewToken;
  String? previewOwner;
  String? error;

  void clear() {
    sequence++;
    if (mounted) {
      setState(() {
        loading = false;
        source = null;
        blocks = null;
        error = null;
      });
    }
  }

  @override
  void initState() {
    super.initState();
    widget.controller.addListener(clear);
  }

  @override
  void didUpdateWidget(covariant _ContentPreview oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      oldWidget.controller.removeListener(clear);
      widget.controller.addListener(clear);
      sequence++;
      loading = false;
      source = null;
      blocks = null;
      error = null;
    }
  }

  @override
  void dispose() {
    sequence++;
    widget.controller.removeListener(clear);
    super.dispose();
  }

  Future<void> preview() async {
    final api = widget.api;
    if (api == null || loading) return;
    final currentSource = widget.controller.text;
    final token = api.token;
    final owner = _accountKey(api.user);
    final currentSequence = ++sequence;
    setState(() { loading = true; source = null; blocks = null; error = null; });
    try {
      final result = await api.previewContent(currentSource);
      if (!mounted || currentSequence != sequence || widget.api != api ||
          api.token != token || _accountKey(api.user) != owner ||
          widget.controller.text != currentSource) {
        if (mounted && currentSequence == sequence) clear();
        return;
      }
      final received = result['blocks'];
      if (received is! List || !_FloorBody(text: currentSource, blocks: received)._hasValidBlocks) {
        throw const FormatException('Invalid preview');
      }
      setState(() {
        loading = false;
        source = currentSource;
        blocks = received;
        previewToken = token;
        previewOwner = owner;
      });
    } catch (_) {
      if (!mounted || currentSequence != sequence || widget.api != api ||
          api.token != token || _accountKey(api.user) != owner ||
          widget.controller.text != currentSource) {
        if (mounted && currentSequence == sequence) clear();
        return;
      }
      setState(() { loading = false; error = '预览暂不可用，正文已保留。'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    final current = previewToken == widget.api?.token && previewOwner == _accountKey(widget.api?.user);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      TextButton(
        key: Key('preview-${widget.name}'),
        onPressed: widget.api == null || loading ? null : preview,
        child: Text(loading ? '预览中…' : '预览正文'),
      ),
      if (error != null) Text(error!),
      if (current && blocks != null && source != null) ...[
        const Text('仅供核对，尚未发表。'),
        _FloorBody(text: source!, blocks: blocks, allowLinks: false),
      ],
    ]);
  }
}

class _FloorBody extends StatelessWidget {
  const _FloorBody({required this.text, this.blocks, this.topicId, this.postNumber, this.allowLinks = true});

  final String text;
  final List<dynamic>? blocks;
  final int? topicId;
  final int? postNumber;
  final bool allowLinks;

  bool get _hasValidBlocks {
    final value = blocks;
    if (value == null || (value.isEmpty && text.trim().isNotEmpty)) return false;
    for (final block in value) {
      if (block is! Map) return false;
      if (block['type'] == 'formula' || block['type'] == 'code') {
        if (block['text'] is! String) return false;
      } else if (block['type'] == 'paragraph' && block['inlines'] is List) {
        for (final item in block['inlines'] as List) {
          if (item is! Map || !{'text', 'code', 'link', 'formula'}.contains(item['type']) || item['text'] is! String) {
            return false;
          }
        }
      } else {
        return false;
      }
    }
    return true;
  }

  Widget _structured(BuildContext context, BoxConstraints constraints) {
    final widgets = <Widget>[];
    var displayIndex = 0;
    var inlineIndex = 0;
    for (final dynamic value in blocks!) {
      final block = value as Map;
      if (block['type'] == 'paragraph') {
        final spans = <InlineSpan>[];
        final links = <Widget>[];
        for (final dynamic value in block['inlines'] as List) {
          final item = value as Map;
          final source = item['text'] as String;
          if (item['type'] == 'formula') {
            spans.add(WidgetSpan(
              alignment: PlaceholderAlignment.middle,
              child: ConstrainedBox(
                constraints: BoxConstraints(maxWidth: constraints.maxWidth),
                child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: _MathExpression(source: source, index: inlineIndex++, display: false),
                ),
              ),
            ));
          } else {
            final href = item['type'] == 'link' ? item['href'] : null;
            final destination = _contentLinkTarget(href);
            if (allowLinks && destination != null) {
              final copy = destination['type'] == 'copy';
              links.add(ConstrainedBox(
                constraints: BoxConstraints(maxWidth: constraints.maxWidth),
                child: OutlinedButton(
                  onPressed: () async {
                    if (copy) {
                      try {
                        await Clipboard.setData(ClipboardData(text: destination['href'] as String));
                        if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('链接已复制。')));
                      } catch (_) {
                        if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('复制链接失败，请重试。')));
                      }
                      return;
                    }
                    final args = Map<String, Object?>.of(destination);
                    if (args['type'] == 'problem' && topicId != null && postNumber != null) {
                      args['returnTopicId'] = topicId;
                      args['returnPostNumber'] = postNumber;
                    }
                    _pushRestorableRoute(context, args);
                  },
                  child: Text('${copy ? '复制链接：' : '打开：'}$source', maxLines: 2, overflow: TextOverflow.ellipsis),
                ),
              ));
            }
            spans.add(TextSpan(
              text: href is String && href.isNotEmpty ? '$source ($href)' : source,
              style: item['type'] == 'code' ? const TextStyle(fontFamily: 'monospace') : null,
            ));
          }
        }
        widgets.add(Padding(padding: const EdgeInsets.only(bottom: 8), child: Text.rich(TextSpan(children: spans))));
        if (links.isNotEmpty) widgets.add(Wrap(spacing: 8, runSpacing: 4, children: links));
      } else if (block['type'] == 'formula') {
        final index = displayIndex++;
        widgets.add(Container(
          key: Key('formula-block-$index'),
          padding: const EdgeInsets.symmetric(vertical: 6),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.surfaceContainerHighest,
            borderRadius: BorderRadius.circular(4),
          ),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: _MathExpression(source: block['text'] as String, index: index, display: true),
          ),
        ));
      } else {
        widgets.add(Container(
          padding: const EdgeInsets.all(8),
          color: Theme.of(context).colorScheme.surfaceContainerHighest,
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Text(block['text'] as String, softWrap: false),
          ),
        ));
      }
    }
    if (displayIndex > 0 || inlineIndex > 0) {
      widgets.add(Padding(
        padding: const EdgeInsets.only(top: 4),
        child: Text('点按公式可查看、复制源码。', style: Theme.of(context).textTheme.bodySmall),
      ));
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: widgets);
  }

  @override
  Widget build(BuildContext context) {
    if (_hasValidBlocks) return LayoutBuilder(builder: _structured);
    final pattern = RegExp(r'(```.*?```|`(?:(?!\n\s*\n)[^`])+`|\$\$.*?\$\$|\\\(.*?\\\))', dotAll: true);
    final matches = pattern.allMatches(text).toList();
    if (matches.isEmpty) return Text(text);
    return LayoutBuilder(
      builder: (context, constraints) {
        final blocks = <Widget>[];
        final spans = <InlineSpan>[];
        var cursor = 0;
        var displayIndex = 0;
        var inlineIndex = 0;
        void flushText() {
          if (spans.isEmpty) return;
          blocks.add(Text.rich(TextSpan(children: List.of(spans))));
          spans.clear();
        }
        for (final match in matches) {
          final token = match.group(0)!;
          if (token.startsWith('`') && !token.startsWith('```')) continue;
          if (match.start > cursor) spans.add(TextSpan(text: text.substring(cursor, match.start)));
          if (token.startsWith(r'\(')) {
            final index = inlineIndex++;
            spans.add(WidgetSpan(
              alignment: PlaceholderAlignment.middle,
              child: ConstrainedBox(
                constraints: BoxConstraints(maxWidth: constraints.maxWidth),
                child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: _MathExpression(source: token.substring(2, token.length - 2), index: index, display: false),
                ),
              ),
            ));
          } else if (token.startsWith(r'$$')) {
            flushText();
            final index = displayIndex++;
            blocks.add(Container(
              key: Key('formula-block-$index'),
              padding: const EdgeInsets.symmetric(vertical: 6),
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.surfaceContainerHighest,
                borderRadius: BorderRadius.circular(4),
              ),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: _MathExpression(source: token.substring(2, token.length - 2), index: index, display: true),
              ),
            ));
          } else if (token.startsWith('```')) {
            flushText();
            blocks.add(Container(
              padding: const EdgeInsets.all(8),
              color: Theme.of(context).colorScheme.surfaceContainerHighest,
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Text(token.substring(3, token.length - 3), softWrap: false),
              ),
            ));
          }
          cursor = match.end;
        }
        if (cursor < text.length) spans.add(TextSpan(text: text.substring(cursor)));
        flushText();
        if (displayIndex > 0 || inlineIndex > 0) {
          blocks.add(Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text('点按公式可查看、复制源码。', style: Theme.of(context).textTheme.bodySmall),
          ));
        }
        return Column(crossAxisAlignment: CrossAxisAlignment.start, children: blocks);
      },
    );
  }
}

class _MathExpression extends StatelessWidget {
  const _MathExpression({required this.source, required this.index, required this.display});

  final String source;
  final int index;
  final bool display;

  @override
  Widget build(BuildContext context) {
    final kind = display ? 'display' : 'inline';
    final formula = source.length > 10000
        ? Text('公式过长，保留源码：$source')
        : Math.tex(
            source.trim(),
            key: Key('math-$kind-$index'),
            mathStyle: display ? MathStyle.display : MathStyle.text,
            settings: const TexParserSettings(maxExpand: 1000),
            onErrorFallback: (_) => Text('公式无法排版：$source'),
          );
    return Semantics(
      button: true,
      label: '查看公式源码',
      child: InkWell(
        key: Key('math-source-$kind-$index'),
        onTap: () => showDialog<void>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('公式源码'),
            content: SingleChildScrollView(child: SelectableText(source)),
            actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('关闭'))],
          ),
        ),
        child: formula,
      ),
    );
  }
}

class ProblemPage extends StatefulWidget {
  const ProblemPage({
    super.key,
    required this.bundle,
    this.uid = 'Q-A',
    this.returnTopicId,
    this.returnPostNumber,
    this.api,
  });

  final DemoBundle bundle;
  final String uid;
  final int? returnTopicId;
  final int? returnPostNumber;
  final CommunityApi? api;

  @override
  State<ProblemPage> createState() => _ProblemPageState();
}

class _ProblemPageState extends State<ProblemPage> with RouteAware, WidgetsBindingObserver, _PublicReadLifecycle<ProblemPage> {
  Map<String, dynamic>? problem;
  String? error;
  bool loading = false;

  @override
  void initState() {
    super.initState();
    if (widget.api == null && widget.uid == 'Q-A') {
      problem = widget.bundle.problem;
    }
    reload();
  }

  @override
  Future<void> reload() async {
    final api = widget.api;
    if (api == null) return;
    final epoch = ++_readEpoch;
    setState(() {
      problem = null;
      error = null;
      loading = true;
    });
    try {
      final result = await api.getPublic('/api/v1/problems/${widget.uid}');
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        problem = result;
        loading = false;
      });
    } on ApiException catch (exc) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        error = exc.message;
        loading = false;
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        error = '问题档案暂时不能读取，请重试。';
        loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final item = problem;
    if (item == null) {
      return Scaffold(
        appBar: AppBar(title: Text(widget.uid)),
        body: Center(
          child: loading
              ? const CircularProgressIndicator()
              : Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(error ?? '没有这个公开问题。'),
                    if (widget.api != null && error != null)
                      TextButton(onPressed: reload, child: const Text('重试')),
                  ],
                ),
        ),
      );
    }
    final sources = (item['sources'] as List? ?? const [])
        .cast<Map<String, dynamic>>();
    final events = (item['events'] as List? ?? const [])
        .cast<Map<String, dynamic>>();
    final supersededBy = <String, List<String>>{};
    for (final event in events) {
      final previous = event['supersedesId'];
      final id = event['id'];
      if (previous is String && id is String) {
        (supersededBy[previous] ??= []).add(id);
      }
    }
    final discussions = (item['discussions'] as List? ?? const [])
        .cast<Map<String, dynamic>>();
    final hasReturnFloor = widget.returnTopicId != null && widget.returnTopicId! > 0 &&
        widget.returnPostNumber != null && widget.returnPostNumber! > 0 &&
        discussions.any((discussion) => discussion['topicId'] == widget.returnTopicId);
    return Scaffold(
      appBar: AppBar(title: Text(item['problemUid'] as String)),
      body: ListView(
        restorationId: 'problem-${widget.uid}',
        children: [
          ListTile(title: Text(item['title'] as String)),
          ListTile(title: Text(item['overallStatusLabel'] as String)),
          if (item['scopeKind'] == 'special_case')
            const ListTile(title: Text('这是特例，不改变原题总体状态。')),
          ListTile(title: Text(item['statement'] as String)),
          if ((item['assumptions'] as String?)?.isNotEmpty == true)
            ListTile(title: Text('假设：${item['assumptions']}')),
          if (hasReturnFloor)
            ListTile(
              key: const Key('back-floor'),
              title: Text('返回讨论 ${widget.returnTopicId} 第 ${widget.returnPostNumber} 楼'),
              onTap: () => Navigator.of(context).pop(),
            ),
          for (final discussion in discussions)
            ListTile(
              key: Key('related-floor-${discussion['topicId']}-${discussion['postNumber']}'),
              title: Text('查看相关讨论 ${discussion['topicId']} 第 ${discussion['postNumber']} 楼'),
              onTap: () => openDiscussion(context, widget.bundle,
                discussion['topicId'] as int, discussion['postNumber'] as int, api: widget.api),
            ),
          for (final source in sources)
            ListTile(
              key: Key('source-${source['id']}'),
              title: Text(source['title'] as String),
              subtitle: Text(source['locator'] as String? ?? ''),
              onTap: () => _pushRestorableRoute(context, {
                'type': 'source',
                'sourceId': source['id'] as String,
              }),
            ),
          if (events.isNotEmpty)
            const ListTile(title: Text('证据时间线'), subtitle: Text('事件记录的接纳状态不等于原题总体已核验；请同时查看范围和后续更正。')),
          for (final event in events) _evidenceTile(context, event, supersededBy),
        ],
      ),
    );
  }
}

String _evidenceLabel(Object? supplied, Object? code, Map<String, String> labels, String fallback) {
  if (supplied is String && supplied.isNotEmpty) return supplied;
  return labels[code] ?? '$fallback（${code ?? '未注明'}）';
}

Map<String, Object?>? _evidenceSourceRoute(Object? href) {
  if (href is! String) return null;
  final source = RegExp(r'^/sources/([A-Za-z0-9_-]+)$').firstMatch(href);
  if (source != null) return {'type': 'source', 'sourceId': source.group(1)!};
  final floor = RegExp(r'^/discussions/([0-9]+)#post-([0-9]+)$').firstMatch(href);
  if (floor == null) return null;
  final topicId = int.tryParse(floor.group(1)!);
  final postNumber = int.tryParse(floor.group(2)!);
  if (topicId == null || postNumber == null || topicId < 1 || postNumber < 1 ||
      topicId > 9007199254740991 || postNumber > 9007199254740991) {
    return null;
  }
  return {'type': 'discussion', 'topicId': topicId, 'postNumber': postNumber};
}

Widget _evidenceTile(BuildContext context, Map<String, dynamic> event, Map<String, List<String>> supersededBy) {
  final id = event['id']?.toString() ?? '';
  final type = _evidenceLabel(event['typeLabel'], event['type'], const {
    'author_claim': '作者主张', 'formal_verification': '形式化核验',
    'overall_verification': '总体核验', 'independent_review': '独立评审', 'paper_acceptance': '论文接收', 'retraction': '撤回',
  }, '其他事件');
  final scope = _evidenceLabel(event['scopeLabel'], event['scope'], const {
    'overall': '原题总体', 'special_case': '特例',
  }, '其他范围');
  final verification = _evidenceLabel(event['verificationStatusLabel'], event['verificationStatus'], const {
    'submitted': '已提交，待核验', 'accepted': '已接纳',
  }, '状态未识别');
  final precision = _evidenceLabel(event['datePrecisionLabel'], event['datePrecision'], const {
    'year': '年份', 'month': '月份', 'day': '日期',
  }, '精度未注明');
  final source = (event['sourceTitle'] as String?)?.trim();
  final href = event['sourceHref'];
  final route = _evidenceSourceRoute(href);
  final updates = (supersededBy[id] ?? []).toList()..sort();
  final basis = (event['basisEventIds'] is List) ? (event['basisEventIds'] as List).whereType<String>().where((id) => id.isNotEmpty).toList() : <String>[];
  final basisState = event['basisState'];
  return ListTile(
    key: Key('event-$id'),
    title: Text('$id · ${event['occurredOn'] ?? '日期未注明'}${event['datePrecision'] == 'year' ? '（只记年份）' : '（精度：$precision）'} · $type'),
    subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('范围：$scope；适用陈述：${event['statementRef'] ?? '未注明'}'),
      Text('核验状态：$verification'),
      if (event['sourceVersionState'] == 'changed') const Text('来源楼层版本已变化，原核验需要重新确认。')
      else if (event['sourceVersionState'] == 'unverified') const Text('来源楼层版本未记录，原核验需要重新确认。')
      else if (event['sourceVersionState'] == 'unavailable') const Text('来源楼层目前无法核对，原核验需要重新确认。'),
      if (basisState == 'valid' && basis.isNotEmpty) Text('总体核验依据：${basis.join('、')}')
      else if (basisState == 'unavailable' || (basisState == 'valid' && basis.isEmpty)) const Text('总体核验依据目前不可用或已失效。')
      else if (basisState == 'not_recorded') const Text('此总体核验记录未关联可追溯的依据。'),
      if (route == null) Text('来源：${source == null || source.isEmpty ? '未提供来源' : source}')
      else TextButton(
        key: Key('event-source-$id'),
        onPressed: () => _pushRestorableRoute(context, route),
        child: Text('来源：${source == null || source.isEmpty ? '查看来源' : source}'),
      ),
      if (href is String && href.isNotEmpty) ...[
        Text('来源地址：$href'),
        TextButton(
          key: Key('event-copy-$id'),
          onPressed: () async {
            await Clipboard.setData(ClipboardData(text: href));
            if (context.mounted) {
              ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('来源地址已复制。')));
            }
          },
          child: const Text('复制来源地址'),
        ),
      ],
      if (event['supersedesId'] is String && (event['supersedesId'] as String).isNotEmpty)
        Text('更正或撤回事件：${event['supersedesId']}'),
      if (updates.isNotEmpty) Text('后续更正或撤回：${updates.join('、')}'),
    ]),
  );
}

class SourcePage extends StatefulWidget {
  const SourcePage({
    super.key,
    required this.bundle,
    required this.sourceId,
    this.api,
  });

  final DemoBundle bundle;
  final String sourceId;
  final CommunityApi? api;

  @override
  State<SourcePage> createState() => _SourcePageState();
}

class _SourcePageState extends State<SourcePage> with RouteAware, WidgetsBindingObserver, _PublicReadLifecycle<SourcePage> {
  Map<String, dynamic>? source;
  String? error;
  bool loading = false;

  @override
  void initState() {
    super.initState();
    if (widget.api == null) {
      final sources = (widget.bundle.raw['sourceDetails'] as List? ?? const []).cast<Map<String, dynamic>>();
      for (final candidate in sources) {
        if (candidate['id'] == widget.sourceId) {
          source = candidate;
          break;
        }
      }
    }
    reload();
  }

  @override
  Future<void> reload() async {
    final api = widget.api;
    if (api == null) return;
    final epoch = ++_readEpoch;
    setState(() {
      source = null;
      error = null;
      loading = true;
    });
    try {
      final result = await api.getPublic('/api/v1/sources/${widget.sourceId}');
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        source = result;
        loading = false;
      });
    } on ApiException catch (exc) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        error = exc.message;
        loading = false;
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        error = '来源暂时不能读取，请重试。';
        loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final item = source;
    if (item == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('来源')),
        body: Center(
          child: loading
              ? const CircularProgressIndicator()
              : Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(error ?? '没有这个公开来源。'),
                    if (widget.api != null && error != null)
                      TextButton(onPressed: reload, child: const Text('重试')),
                  ],
                ),
        ),
      );
    }
    return Scaffold(
      appBar: AppBar(title: Text(item['title'] as String)),
      body: ListView(
        restorationId: 'source-${widget.sourceId}',
        children: [
          ListTile(title: Text(item['note'] as String? ?? '')),
          if (item['locator'] is String)
            ListTile(title: Text(item['locator'] as String)),
          if (item['problemUid'] is String && (item['problemUid'] as String).isNotEmpty)
            ListTile(title: Text('关联问题：${item['problemUid']}')),
          if (item['href'] is String && (item['href'] as String).isNotEmpty)
            ListTile(
              title: Text(item['href'] as String),
              subtitle: TextButton(
                onPressed: () => Clipboard.setData(ClipboardData(text: item['href'] as String)),
                child: const Text('复制来源地址'),
              ),
            ),
        ],
      ),
    );
  }
}

bool _validPublicHandle(Object? handle) =>
    handle is String && RegExp(r'^[a-z0-9-]{3,32}$').hasMatch(handle);

void _openPublicProfile(BuildContext context, String handle) {
  if (!_validPublicHandle(handle)) return;
  _pushRestorableRoute(context, {'type': 'public-profile', 'handle': handle});
}

class PublicProfilePage extends StatefulWidget {
  const PublicProfilePage({super.key, required this.handle});
  final String handle;

  @override
  State<PublicProfilePage> createState() => _PublicProfilePageState();
}

class _PublicProfilePageState extends State<PublicProfilePage>
    with RouteAware, WidgetsBindingObserver, _PublicReadLifecycle<PublicProfilePage> {
  CommunityApi? currentApi;
  bool bound = false;
  bool loading = false;
  String? error;
  Map<String, dynamic>? profile;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final api = CommunityScope.of(context).api;
    if (!bound || !identical(currentApi, api)) {
      bound = true;
      currentApi = api;
      reload();
    }
  }

  @override
  void didUpdateWidget(covariant PublicProfilePage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.handle != widget.handle) reload();
  }

  @override
  Future<void> reload() async {
    final api = currentApi;
    final epoch = ++_readEpoch;
    setState(() {
      profile = null;
      loading = api != null && _validPublicHandle(widget.handle);
      error = !_validPublicHandle(widget.handle)
          ? '个人资料链接无效。'
          : api == null ? '离线演示未提供个人资料，请连接网站后重试。' : null;
    });
    if (!loading || api == null) return;
    try {
      final raw = await api.getPublic('/api/v1/users/${Uri.encodeComponent(widget.handle)}');
      if (!mounted || epoch != _readEpoch || !identical(currentApi, api)) return;
      if (raw['handle'] != widget.handle || raw['nickname'] is! String || raw['contributions'] is! List) {
        throw const FormatException('Invalid public profile');
      }
      final contributions = <Map<String, dynamic>>[];
      for (final item in raw['contributions'] as List) {
        if (item is! Map || item['topicId'] is! int || (item['topicId'] as int) <= 0 ||
            (item['topicId'] as int) > 9007199254740991 || item['title'] is! String ||
            (item['state'] != null && item['state'] != 'published') ||
            (item['visibility'] != null && item['visibility'] != 'public')) {
          continue;
        }
        contributions.add({'topicId': item['topicId'], 'title': item['title']});
      }
      setState(() {
        profile = {
          'nickname': raw['nickname'],
          'bio': raw['bio'] is String ? raw['bio'] : '',
          'researchAreas': raw['researchAreas'] is List ? (raw['researchAreas'] as List).whereType<String>().toList() : <String>[],
          'campusBadge': raw['campusBadge'] == true,
          'publicTrustLevel': raw['publicTrustLevel'] is String ? raw['publicTrustLevel'] : '暂不可用',
          'contributions': contributions,
        };
        loading = false;
      });
    } on ApiException catch (exception) {
      if (!mounted || epoch != _readEpoch || !identical(currentApi, api)) return;
      setState(() { loading = false; error = exception.message; });
    } catch (_) {
      if (!mounted || epoch != _readEpoch || !identical(currentApi, api)) return;
      setState(() { loading = false; error = '公开资料暂时无法读取，请稍后重试。'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = profile;
    if (data == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('公开资料')),
        body: Center(child: loading ? const CircularProgressIndicator() : Column(
          mainAxisSize: MainAxisSize.min,
          children: [Text(error ?? '没有这个公开资料。'), if (currentApi != null) TextButton(onPressed: reload, child: const Text('重试'))],
        )),
      );
    }
    final contributions = (data['contributions'] as List).cast<Map<String, dynamic>>();
    final areas = (data['researchAreas'] as List).cast<String>();
    return Scaffold(
      appBar: AppBar(title: const Text('公开资料')),
      body: ListView(children: [
        ListTile(title: Text(data['nickname'] as String), subtitle: Text('@${widget.handle}${data['campusBadge'] == true ? ' · 校内标识' : ''}')),
        ListTile(title: Text('公开信任等级：${data['publicTrustLevel']}')),
        ListTile(title: const Text('简介'), subtitle: Text((data['bio'] as String).isEmpty ? '暂无简介。' : data['bio'] as String)),
        if (areas.isNotEmpty) ListTile(title: Text('研究方向：${areas.join('、')}')),
        const ListTile(title: Text('公开发表')),
        if (contributions.isEmpty) const ListTile(title: Text('还没有公开主题。')),
        for (final item in contributions)
          ListTile(
            key: Key('public-contribution-${item['topicId']}'),
            title: Text(item['title'] as String),
            onTap: () => _pushRestorableRoute(context, {'type': 'discussion', 'topicId': item['topicId'] as int, 'postNumber': 1}),
          ),
      ]),
    );
  }
}

class CommunityTab extends StatefulWidget {
  const CommunityTab({super.key, required this.bundle, this.api});

  final DemoBundle bundle;
  final CommunityApi? api;

  @override
  State<CommunityTab> createState() => _CommunityTabState();
}

bool _validCommunitySlug(Object? value) => value is String &&
    RegExp(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$').hasMatch(value);

class _CommunityTabState extends State<CommunityTab>
    with RouteAware, WidgetsBindingObserver, _PublicReadLifecycle<CommunityTab> {
  late List<Map<String, dynamic>> groups = widget.api == null ? fixtureGroups() : [];
  String? error;
  bool loading = false;

  List<Map<String, dynamic>> fixtureGroups() =>
      ((widget.bundle.raw['communities'] as Map<String, dynamic>)['groups'] as List)
          .cast<Map<String, dynamic>>();

  @override
  void initState() {
    super.initState();
    reload();
  }

  @override
  void didUpdateWidget(covariant CommunityTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.api != widget.api) {
      _readEpoch++;
      if (widget.api == null) {
        groups = fixtureGroups();
        error = null;
        loading = false;
      } else {
        reload();
      }
    }
  }

  @override
  Future<void> reload() async {
    final api = widget.api;
    if (api == null) return;
    final epoch = ++_readEpoch;
    setState(() {
      groups = [];
      error = null;
      loading = true;
    });
    try {
      final body = await api.getPublic('/api/v1/communities');
      final resultGroups = body['groups'];
      if (resultGroups is! List) throw const FormatException('invalid groups');
      final entries = <Map<String, dynamic>>[];
      final seenGroups = <String>{};
      final seenSlugs = <String>{};
      for (final group in resultGroups) {
        if (group is! Map || group['name'] is! String || (group['name'] as String).trim().isEmpty ||
            !seenGroups.add(group['name'] as String) || group['communities'] is! List) {
          throw const FormatException('invalid group');
        }
        final rows = <Map<String, dynamic>>[];
        for (final item in group['communities'] as List) {
          if (item is! Map<String, dynamic> || item['name'] is! String ||
              (item['name'] as String).isEmpty || !_validCommunitySlug(item['slug'])) {
            throw const FormatException('invalid community');
          }
          if (seenSlugs.add(item['slug'] as String)) rows.add(item);
        }
        if (rows.isNotEmpty) entries.add({'name': group['name'], 'communities': rows});
      }
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      setState(() {
        groups = entries;
        loading = false;
      });
    } on ApiException catch (exc) {
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      setState(() {
        error = exc.message;
        loading = false;
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      setState(() {
        error = '专题暂时不能读取，请重试。';
        loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      restorationId: 'community-index',
      children: [
        if (widget.api != null)
          ListTile(
            key: const Key('reload-communities'),
            title: Text(loading ? '正在读取专题…' : '重新读取专题'),
            onTap: loading ? null : reload,
          ),
        if (error != null) ListTile(title: Text(error!)),
        if (error == null && !loading && groups.isEmpty)
          const ListTile(title: Text('暂时没有公开专题。')),
        for (final group in groups)
          ExpansionTile(
            key: PageStorageKey('community-group:${widget.api == null ? 'fixture' : widget.api!.origin}\u0000${group['name']}'),
            title: Text(group['name'] as String),
            initiallyExpanded: true,
            children: [
              for (final item in (group['communities'] as List).cast<Map<String, dynamic>>())
                ListTile(
                  key: Key('community-${item['slug']}'),
                  title: Text(item['name'] as String),
                  onTap: () {
                    if (loading || error != null || _readRoute?.isCurrent != true ||
                        !groups.any((row) => row['name'] == group['name'] &&
                          (row['communities'] as List).any((entry) => entry['slug'] == item['slug']))) {
                      return;
                    }
                    _pushRestorableRoute(context, {
                      'type': 'community',
                      'slug': item['slug'] as String,
                      'name': item['name'] as String,
                      'empty': item['empty'] == true,
                    });
                  },
                ),
            ],
          ),
      ],
    );
  }
}

class CommunityPage extends StatefulWidget {
  const CommunityPage({
    super.key,
    required this.bundle,
    required this.slug,
    required this.name,
    required this.empty,
    this.api,
  });

  final DemoBundle bundle;
  final String slug;
  final String name;
  final bool empty;
  final CommunityApi? api;

  @override
  State<CommunityPage> createState() => _CommunityPageState();
}

class _CommunityPageState extends State<CommunityPage>
    with RestorationMixin, RouteAware, WidgetsBindingObserver, _PublicReadLifecycle<CommunityPage> {
  Map<String, dynamic>? community;
  String? error;
  bool loading = false;
  bool loadingMore = false;
  String? moreError;
  final restoredSort = RestorableString('activity');
  final savedPosition = RestorableStringN(null);
  String get sort => restoredSort.value;
  set sort(String value) => restoredSort.value = value;
  bool userScrolling = false;
  bool showBackToTop = false;
  final topicViewportKey = GlobalKey();
  final topicScroll = ScrollController();
  final topicKeys = <int, GlobalKey>{};
  int pagesLoaded = 0;
  ({int id, String slug, String sort, String? origin, int pages, double offset})? returnPosition;

  @override
  void initState() {
    super.initState();
    topicScroll.addListener(updateBackToTop);
  }

  void updateBackToTop() {
    final show = topicScroll.hasClients && topicScroll.offset > 240;
    if (mounted && show != showBackToTop) setState(() { showBackToTop = show; });
  }

  void backToTop() {
    if (!topicScroll.hasClients) return;
    userScrolling = false;
    returnPosition = null;
    savedPosition.value = null;
    topicScroll.jumpTo(0);
  }

  @override
  String get restorationId => 'community-page';

  @override
  void restoreState(RestorationBucket? oldBucket, bool initialRestore) {
    registerForRestoration(restoredSort, 'sort');
    registerForRestoration(savedPosition, 'position');
    if (!['activity', 'new'].contains(sort)) sort = 'activity';
    if (widget.api == null) { community = fixtureCommunity(); pagesLoaded = 1; }
    try {
      final value = jsonDecode(savedPosition.value ?? 'null');
      if (value is Map && value['id'] is int && value['id'] > 0 && value['id'] <= 9007199254740991 &&
          value['slug'] is String && value['sort'] is String &&
          (value['origin'] == null || value['origin'] is String) && value['pages'] is int &&
          value['pages'] > 0 && value['pages'] <= 1000 && value['offset'] is num &&
          (value['offset'] as num).isFinite && value['offset'] >= 0) {
        returnPosition = (id: value['id'] as int, slug: value['slug'] as String, sort: value['sort'] as String,
          origin: value['origin'] as String?, pages: value['pages'] as int, offset: (value['offset'] as num).toDouble());
      } else { savedPosition.value = null; }
    } catch (_) { savedPosition.value = null; }
    final epoch = _readEpoch;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && epoch == _readEpoch && _readRoute?.isCurrent == true) reload();
    });
  }

  GlobalKey keyForTopic(int id) => topicKeys.putIfAbsent(id, () => GlobalKey());

  List<Map<String, dynamic>> currentTopics() => [
    ...((community?['pinned'] as List?) ?? const []).cast<Map<String, dynamic>>(),
    ...((community?['items'] as List?) ?? const []).cast<Map<String, dynamic>>(),
  ];

  void rememberTopicPosition(int selected, {bool onlySave = false}) {
    final viewport = topicViewportKey.currentContext?.findRenderObject();
    var first = selected;
    if (viewport is RenderBox && viewport.hasSize) {
      final bounds = viewport.localToGlobal(Offset.zero) & viewport.size;
      for (final item in currentTopics()) {
        final id = item['id'] as int;
        final box = topicKeys[id]?.currentContext?.findRenderObject();
        if (box is RenderBox && box.hasSize && (box.localToGlobal(Offset.zero) & box.size).overlaps(bounds)) {
          first = id;
          break;
        }
      }
    }
    final position = (id: first, slug: widget.slug, sort: sort, origin: widget.api?.origin,
      pages: pagesLoaded < 1 ? 1 : pagesLoaded, offset: topicScroll.hasClients ? topicScroll.offset : 0.0);
    if (!onlySave) returnPosition = position;
    savedPosition.value = jsonEncode({'id': position.id, 'slug': position.slug, 'sort': position.sort,
      'origin': position.origin, 'pages': position.pages, 'offset': position.offset});
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if ((state == AppLifecycleState.hidden || state == AppLifecycleState.paused) &&
        _readRoute?.isCurrent == true && returnPosition == null && currentTopics().isNotEmpty) {
      rememberTopicPosition(currentTopics().first['id'] as int);
    }
    super.didChangeAppLifecycleState(state);
  }

  void restoreTopic(int id, double offset, int epoch, {int attempt = 0}) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || epoch != _readEpoch || _readRoute?.isCurrent != true || !topicScroll.hasClients) return;
      if (attempt == 0) {
        topicScroll.jumpTo(offset.clamp(0.0, topicScroll.position.maxScrollExtent));
        restoreTopic(id, offset, epoch, attempt: 1);
        return;
      }
      final target = topicKeys[id]?.currentContext;
      if (target != null) {
        Scrollable.ensureVisible(target, alignment: 0, duration: Duration.zero);
        return;
      }
      final topics = currentTopics();
      final index = topics.indexWhere((item) => item['id'] == id);
      if (index < 0 || topics.isEmpty) return;
      if (attempt >= 12) {
        setState(() { moreError = '已重新读取讨论，暂时无法定位上次阅读位置。'; });
        return;
      }
      final max = topicScroll.position.maxScrollExtent;
      var estimate = max * index / topics.length;
      if (attempt > 1) {
        final viewport = topicViewportKey.currentContext?.findRenderObject();
        if (viewport is RenderBox && viewport.hasSize) {
          final bounds = viewport.localToGlobal(Offset.zero) & viewport.size;
          final visible = <int>[];
          for (var i = 0; i < topics.length; i++) {
            final box = topicKeys[topics[i]['id']]?.currentContext?.findRenderObject();
            if (box is RenderBox && box.hasSize && (box.localToGlobal(Offset.zero) & box.size).overlaps(bounds)) visible.add(i);
          }
          if (visible.isNotEmpty && (index < visible.first || index > visible.last)) {
            final distance = index < visible.first ? visible.first - index : index - visible.last;
            var step = distance * (max + bounds.height) / topics.length;
            if (step < bounds.height / 2) step = bounds.height / 2;
            estimate = topicScroll.offset + (index < visible.first ? -step : step);
          }
        }
      }
      topicScroll.jumpTo(estimate.clamp(0.0, max));
      restoreTopic(id, offset, epoch, attempt: attempt + 1);
    });
    WidgetsBinding.instance.scheduleFrame();
  }

  String communityPath(String order, [String? cursor]) {
    final query = <String>[];
    if (order == 'new') query.add('sort=new');
    if (cursor != null) query.add('cursor=${Uri.encodeQueryComponent(cursor)}');
    final suffix = query.isEmpty ? '' : '?${query.join('&')}';
    return '/api/v1/communities/${Uri.encodeComponent(widget.slug)}$suffix';
  }

  Map<String, dynamic> fixtureCommunity() {
    final matching = widget.bundle.communities.where((item) => item['slug'] == widget.slug);
    final base = matching.isEmpty
        ? <String, dynamic>{'slug': widget.slug, 'name': widget.name, 'description': ''}
        : Map<String, dynamic>.from(matching.first);
    final items = widget.bundle.topTopics.where((topic) => topic['communitySlug'] == widget.slug).toList();
    final field = sort == 'new' ? 'publishedAt' : 'lastPublicActivityAt';
    items.sort((a, b) {
      final left = a[field] is String ? a[field] as String : '';
      final right = b[field] is String ? b[field] as String : '';
      final order = right.compareTo(left);
      return order != 0 ? order : (a['id'] as int).compareTo(b['id'] as int);
    });
    return {...base, 'topicsState': 'ok', 'sort': sort, 'pinned': <Map<String, dynamic>>[],
      'items': items, 'nextCursor': null, 'empty': items.isEmpty};
  }

  Map<String, dynamic> checkedCommunity(Map<String, dynamic> body, String requestedSort) {
    if (body['slug'] != widget.slug || body['name'] is! String || (body['name'] as String).isEmpty ||
        body['sort'] != requestedSort || !['ok', 'unavailable'].contains(body['topicsState']) ||
        body['pinned'] is! List || body['items'] is! List ||
        !body.containsKey('nextCursor') || (body['nextCursor'] != null &&
          (body['nextCursor'] is! String || (body['nextCursor'] as String).isEmpty))) {
      throw const FormatException('invalid community response');
    }
    for (final topic in [...body['pinned'] as List, ...body['items'] as List]) {
      if (topic is! Map<String, dynamic> || topic['id'] is! int || (topic['id'] as int) < 1 ||
          (topic['id'] as int) > 9007199254740991 || topic['title'] is! String ||
          (topic['title'] as String).isEmpty || topic['communitySlug'] != widget.slug) {
        throw const FormatException('invalid community topic');
      }
    }
    return body;
  }

  List<Map<String, dynamic>> uniqueTopics(List items, Set<int> seen) => [
    for (final item in items.cast<Map<String, dynamic>>())
      if (seen.add(item['id'] as int)) item,
  ];

  @override
  void dispose() {
    restoredSort.dispose();
    savedPosition.dispose();
    topicScroll.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant CommunityPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.api != widget.api || oldWidget.slug != widget.slug) {
      _readEpoch++;
      returnPosition = null;
      savedPosition.value = null;
      topicKeys.clear();
      if (oldWidget.slug != widget.slug) sort = 'activity';
      if (widget.api == null) {
        community = fixtureCommunity();
        pagesLoaded = 1;
        error = null;
        loading = false;
        loadingMore = false;
        moreError = null;
      } else {
        reload();
      }
    }
  }

  @override
  Future<void> reload() async {
    final api = widget.api;
    final epoch = ++_readEpoch;
    final requestedSort = sort;
    var position = returnPosition;
    if (position != null && (position.slug != widget.slug || position.sort != requestedSort || position.origin != api?.origin)) {
      position = null;
      returnPosition = null;
      savedPosition.value = null;
    }
    if (api == null) {
      returnPosition = null;
      if (position != null && currentTopics().any((item) => item['id'] == position!.id)) {
        restoreTopic(position.id, position.offset, epoch);
      }
      return;
    }
    setState(() {
      community = null;
      error = null;
      loading = true;
      loadingMore = false;
      moreError = null;
      userScrolling = false;
    });
    try {
      if (!_validCommunitySlug(widget.slug)) throw const FormatException('invalid slug');
      final body = checkedCommunity(await api.getPublic(communityPath(requestedSort)), requestedSort);
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      if (body['topicsState'] != 'ok') throw ApiException(503, '专题讨论暂时不能核对，请稍后重试。');
      var seen = <int>{};
      var pinned = uniqueTopics(body['pinned'] as List, seen);
      var items = uniqueTopics(body['items'] as List, seen);
      var cursor = body['nextCursor'] as String?;
      var pages = 1;
      String? recoveryError;
      while (position != null && ![...pinned, ...items].any((item) => item['id'] == position!.id) &&
          cursor != null && pages < position.pages) {
        try {
          final next = checkedCommunity(await api.getPublic(communityPath(requestedSort, cursor)), requestedSort);
          if (!mounted || epoch != _readEpoch || widget.api != api) return;
          if (next['topicsState'] != 'ok') throw ApiException(503, '专题讨论暂时不可用。');
          seen = <int>{};
          pinned = uniqueTopics(next['pinned'] as List, seen);
          items = [...uniqueTopics(items, seen), ...uniqueTopics(next['items'] as List, seen)];
          pages++;
          final nextCursor = next['nextCursor'] as String?;
          if (nextCursor == cursor) { cursor = null; recoveryError = '专题分页异常，请刷新。'; break; }
          cursor = nextCursor;
        } on ApiException catch (exc) {
          if (!mounted || epoch != _readEpoch || widget.api != api) return;
          if ([403, 404, 503].contains(exc.status) || (exc.status == 409 && exc.code == 'snapshot_expired')) rethrow;
          recoveryError = '暂时无法恢复上次阅读位置，请继续加载或刷新。';
          break;
        } catch (_) {
          if (!mounted || epoch != _readEpoch || widget.api != api) return;
          recoveryError = '暂时无法恢复上次阅读位置，请继续加载或刷新。';
          break;
        }
      }
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      final foundPosition = position != null && [...pinned, ...items].any((item) => item['id'] == position!.id);
      if (position != null && !foundPosition && recoveryError == null) savedPosition.value = null;
      returnPosition = null;
      pagesLoaded = pages;
      setState(() {
        community = {...body, 'pinned': pinned, 'items': items, 'nextCursor': cursor,
          'empty': pinned.isEmpty && items.isEmpty && cursor == null};
        moreError = recoveryError ?? (position != null && !foundPosition ? '上次阅读位置已变化，已显示最新讨论。' : null);
        loading = false;
      });
      if (foundPosition) restoreTopic(position.id, position.offset, epoch);
    } on ApiException catch (exc) {
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      returnPosition = null;
      setState(() {
        error = exc.message;
        loading = false;
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      returnPosition = null;
      setState(() {
        error = '专题暂时不能读取，请重试。';
        loading = false;
      });
    }
  }

  void selectSort(String next) {
    if (_readRoute?.isCurrent != true || next == sort || !['activity', 'new'].contains(next)) return;
    _readEpoch++;
    returnPosition = null;
    savedPosition.value = null;
    topicKeys.clear();
    setState(() {
      sort = next;
      userScrolling = false;
      if (widget.api == null) community = fixtureCommunity();
    });
    if (widget.api != null) reload();
  }

  Future<void> loadMore() async {
    final api = widget.api;
    final current = community;
    final cursor = current?['nextCursor'];
    if (api == null || current == null || cursor is! String || cursor.isEmpty || loadingMore || loading ||
        _readRoute?.isCurrent != true) {
      return;
    }
    final epoch = _readEpoch;
    final requestedSort = sort;
    setState(() { loadingMore = true; moreError = null; });
    try {
      final body = checkedCommunity(await api.getPublic(communityPath(requestedSort, cursor)), requestedSort);
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      if (body['topicsState'] != 'ok') throw ApiException(503, '专题讨论暂时不可用。');
      final seen = <int>{};
      final pinned = uniqueTopics(body['pinned'] as List, seen);
      final items = uniqueTopics(current['items'] as List, seen);
      final extra = uniqueTopics(body['items'] as List, seen);
      final repeated = body['nextCursor'] == cursor;
      final next = repeated ? null : body['nextCursor'];
      pagesLoaded++;
      setState(() {
        community = {...current, 'pinned': pinned, 'items': [...items, ...extra],
          'nextCursor': next, 'empty': pinned.isEmpty && items.isEmpty && extra.isEmpty && next == null};
        loadingMore = false;
        moreError = repeated ? '专题分页异常，请刷新。' : null;
      });
    } on ApiException catch (exc) {
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      setState(() {
        loadingMore = false;
        if ([403, 404, 503].contains(exc.status) || (exc.status == 409 && exc.code == 'snapshot_expired')) {
          community = null;
          error = '专题讨论已变化或暂时不可用，请刷新。';
        } else {
          moreError = exc.message;
        }
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch || widget.api != api) return;
      setState(() { loadingMore = false; moreError = '加载更多失败，请重试。'; });
    }
  }

  Widget sortSelector() => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
    child: Wrap(spacing: 12, children: [
      ChoiceChip(key: const Key('community-sort-activity'), label: const Text('最近活动'),
        selected: sort == 'activity', onSelected: (_) => selectSort('activity')),
      ChoiceChip(key: const Key('community-sort-new'), label: const Text('最新发表'),
        selected: sort == 'new', onSelected: (_) => selectSort('new')),
    ]),
  );

  bool onCommunityScroll(ScrollNotification notification) {
    if (notification.depth != 0) return false;
    if (notification is UserScrollNotification && notification.direction != ScrollDirection.idle) {
      userScrolling = true;
    } else if (notification is ScrollStartNotification && notification.dragDetails != null) {
      userScrolling = true;
    } else if (notification is ScrollEndNotification) {
      final atEnd = userScrolling && notification.metrics.extentAfter <= 96;
      if (userScrolling) {
        final epoch = _readEpoch;
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && epoch == _readEpoch && _readRoute?.isCurrent == true &&
              !loading && currentTopics().isNotEmpty) {
            rememberTopicPosition(currentTopics().first['id'] as int, onlySave: true);
          }
        });
        WidgetsBinding.instance.scheduleFrame();
      }
      userScrolling = false;
      if (atEnd) loadMore();
    }
    return false;
  }

  @override
  Widget build(BuildContext context) {
    final item = community;
    final pinned = (item?['pinned'] as List? ?? const [])
        .cast<Map<String, dynamic>>();
    final topics = (item?['items'] as List? ?? const [])
        .cast<Map<String, dynamic>>();
    Widget topicTile(Map<String, dynamic> topic, {required bool isPinned}) {
      final count = topic['replyCount'] is int ? '${topic['replyCount']} 条回复' : '回复数暂不可用';
      final kindLabel = _topicKindLabel(topic['topicKind']);
      return KeyedSubtree(
        key: keyForTopic(topic['id'] as int),
        child: ListTile(
        key: Key('community-topic-${topic['id']}'),
        title: Text(topic['title'] as String),
        subtitle: Text([if (isPinned) '置顶', if (kindLabel.isNotEmpty) kindLabel, count].join(' · ')),
        onTap: () {
          if (_readRoute?.isCurrent != true || community != item || loading || error != null) return;
          rememberTopicPosition(topic['id'] as int);
          openDiscussion(context, widget.bundle, topic['id'] as int, 1, api: widget.api);
        },
      ));
    }
    return Scaffold(
      appBar: AppBar(title: Text(item?['name'] as String? ?? '专题')),
      floatingActionButton: showBackToTop && !loading && item != null
          ? FloatingActionButton.small(key: const Key('community-back-to-top'), tooltip: '回到顶部',
              onPressed: backToTop, child: const Icon(Icons.arrow_upward))
          : null,
      body: Column(children: [
        sortSelector(),
        Expanded(child: item == null
          ? Center(child: loading
              ? const CircularProgressIndicator()
              : Column(mainAxisSize: MainAxisSize.min, children: [
                  Text(error ?? '专题暂时不能读取。'),
                  if (widget.api != null) TextButton(onPressed: reload, child: const Text('重试')),
                ]))
          : NotificationListener<ScrollNotification>(
            onNotification: onCommunityScroll,
            child: KeyedSubtree(
              key: topicViewportKey,
              child: ListView(
              key: const Key('community-topic-list'),
              controller: topicScroll,
              children: [
          if ((item['description'] as String?)?.isNotEmpty == true &&
              !(item['empty'] == true && item['description'] == '这个专题还没有公开主题。'))
            ListTile(title: Text(item['description'] as String)),
          if (widget.api != null)
            ListTile(
              key: const Key('reload-community'),
              title: const Text('重新读取专题'),
              onTap: reload,
            ),
          if (item['empty'] == true)
            const ListTile(title: Text('这个专题还没有公开主题。')),
          if (pinned.isEmpty && topics.isEmpty && item['nextCursor'] != null)
            const ListTile(title: Text('本页没有公开讨论，可继续加载。')),
          for (final topic in pinned) topicTile(topic, isPinned: true),
          for (final topic in topics) topicTile(topic, isPinned: false),
          if (loadingMore) const ListTile(title: Text('正在加载更多…')),
          if (moreError != null) ListTile(title: Text(moreError!)),
          if (item['nextCursor'] != null && !loadingMore)
            ListTile(key: const Key('community-load-more'), title: const Text('加载更多'), onTap: loadMore),
              ],
            ),
            ),
          )),
      ]),
    );
  }
}

class ProblemTab extends StatefulWidget {
  const ProblemTab({super.key, required this.bundle, this.api});

  final DemoBundle bundle;
  final CommunityApi? api;

  @override
  State<ProblemTab> createState() => _ProblemTabState();
}

class _ProblemTabState extends State<ProblemTab> {
  List<Map<String, dynamic>> items = [];
  String? cursor;
  String? error;
  bool loading = false;
  int epoch = 0;

  @override
  void initState() {
    super.initState();
    if (widget.api == null) {
      items = [widget.bundle.problem];
    } else {
      reload();
    }
  }

  Future<void> reload() async {
    final requestEpoch = ++epoch;
    setState(() { items = []; cursor = null; error = null; loading = true; });
    await _loadPage(requestEpoch, null);
  }

  Future<void> loadMore() async {
    if (loading || cursor == null) return;
    setState(() { loading = true; error = null; });
    await _loadPage(epoch, cursor);
  }

  Future<void> _loadPage(int requestEpoch, String? pageCursor) async {
    try {
      final path = pageCursor == null ? '/api/v1/problems'
          : '/api/v1/problems?cursor=${Uri.encodeQueryComponent(pageCursor)}';
      final response = await widget.api!.getPublic(path);
      final incoming = (response['items'] as List).cast<Map<String, dynamic>>();
      final next = response['nextCursor'] as String?;
      if (!mounted || epoch != requestEpoch) return;
      setState(() {
        final known = items.map((item) => item['problemUid']).toSet();
        for (final item in incoming) {
          if (item['problemUid'] is String && known.add(item['problemUid'])) items.add(item);
        }
        cursor = next == pageCursor && next != null ? null : next;
        error = next == pageCursor && next != null ? '问题列表分页异常，请刷新。' : null;
        loading = false;
      });
    } on ApiException catch (exc) {
      if (!mounted || epoch != requestEpoch) return;
      setState(() { error = exc.message; loading = false; });
    } catch (_) {
      if (!mounted || epoch != requestEpoch) return;
      setState(() { error = '问题列表暂时不能读取，请重试。'; loading = false; });
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      restorationId: 'problem-index',
      children: [
        if (widget.api != null)
          ListTile(key: const Key('reload-problems'), title: const Text('刷新问题列表'), onTap: reload),
        if (loading) const ListTile(title: Text('正在读取问题列表…')),
        if (error != null) ListTile(title: Text(error!)),
        if (!loading && error == null && items.isEmpty) const ListTile(title: Text('还没有公开问题。')),
        for (final problem in items)
          ListTile(
            key: Key('problem-${problem['problemUid']}'),
            title: Text('${problem['problemUid']} ${problem['title']}'),
            subtitle: Text((problem['overallStatusLabel'] as String?) ?? '查看问题与核验状态'),
            onTap: () => openProblem(context, widget.bundle, uid: problem['problemUid'] as String, api: widget.api),
          ),
        if (cursor != null)
          ListTile(key: const Key('load-more-problems'),
            title: Text(loading ? '正在加载…' : '加载更多'), onTap: loading ? null : loadMore),
      ],
    );
  }
}

int _proofIntentCounter = 0;
int _revisionIntentCounter = 0;
int _replyIntentCounter = 0;
int _reportIntentCounter = 0;

String _newReplyIntent() =>
    'app-reply-${DateTime.now().microsecondsSinceEpoch}-${_replyIntentCounter++}';

String _newReportIntent() =>
    'app-report-${DateTime.now().microsecondsSinceEpoch}-${_reportIntentCounter++}';

String _newProofIntent() =>
    'app-proof-${DateTime.now().microsecondsSinceEpoch}-${_proofIntentCounter++}';

String _newRevisionIntent() =>
    'app-revision-${DateTime.now().microsecondsSinceEpoch}-${_revisionIntentCounter++}';

Future<bool?> _confirmPendingEdit(BuildContext context, {bool imageMustBeReselected = false}) => showDialog<bool>(
  context: context,
  builder: (dialogContext) => AlertDialog(
    title: const Text('继续编辑待确认内容？'),
    content: Text('原提交可能已生效，请先在我的发表中核对；再次提交可能重复。恢复后保留正文，不会自动提交。'
        '${imageMustBeReselected ? '原图片可能已用于发表，需要重新选择。' : ''}'),
    actions: [
      TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
      TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('继续编辑')),
    ],
  ),
);

String _submissionStateLabel(Object? state) => switch (state) {
  'published' => '已公开',
  'pending' => '待审',
  'needs_revision' => '退回待修订',
  'draft' => '草稿',
  'withdrawn' => '已撤下',
  _ => state?.toString() ?? '状态未知',
};

String _myTopicStateLabel(Map<String, dynamic> topic) {
  if (topic['state'] == 'published') {
    return switch (topic['publiclyListed']) {
      true => '已公开',
      false => '未公开',
      _ => '公开状态待核对',
    };
  }
  return _submissionStateLabel(topic['state']);
}

String _replyPreview(Map<String, dynamic> reply) {
  final source = reply['sourceMarkdown'] as String? ?? '';
  final compact = source.replaceAll(RegExp(r'\s+'), ' ').trim();
  return compact.length > 120 ? '${compact.substring(0, 120)}…' : compact;
}

String? _accountKey(Map<String, dynamic>? user) {
  final forumUserId = user?['forumUserId'];
  return forumUserId?.toString();
}

class _AccountDiskSlot {
  String? key;
  Object? store;
  bool loading = false;
  bool scheduled = false;
  Object? error;
  int epoch = 0;
  int writes = 0;
  Future<String?>? revision;
}

class AccountTab extends StatefulWidget {
  const AccountTab({super.key, this.api});

  final CommunityApi? api;

  @override
  State<AccountTab> createState() => _AccountTabState();
}

String _appealStateLabel(Object? state) {
  switch (state) {
    case 'none': return '未提交';
    case 'open': return '待复核';
    case 'upheld': return '已维持原决定';
    case 'reversed': return '已撤销原决定';
    case 'adjusted': return '已调整扣分';
    default: return '状态待核对';
  }
}

class _AccountTabState extends State<AccountTab> with RestorationMixin {
  bool revisionRecoveryOpen = false;
  final accountProofDisk = _AccountDiskSlot();
  final accountRevisionDisk = _AccountDiskSlot();
  final email = TextEditingController(text: 'lin.an@campus.example');
  final password = TextEditingController(text: 'fixture-password');
  final nickname = TextEditingController();
  final bio = TextEditingController();
  final researchAreas = TextEditingController();
  final blockHandle = TextEditingController();
  final confirmation = TextEditingController();
  final title = RestorableTextEditingController();
  final body = RestorableTextEditingController();
  final proofProblem = RestorableTextEditingController();
  final proofTopicKind = RestorableString('');
  final proofProblemVersion = RestorableBool(false);
  final proofIntent = RestorableString(_newProofIntent());
  final proofWasSubmitted = RestorableBool(false);
  final proofResultPending = RestorableBool(false);
  final proofOwner = RestorableStringN(null);
  final proofOrigin = RestorableStringN(null);
  final revisionBody = RestorableTextEditingController();
  final revisionTopicId = RestorableInt(-1);
  final revisionExpectedVersion = RestorableInt(0);
  final revisionIntent = RestorableString(_newRevisionIntent());
  final revisionWasSubmitted = RestorableBool(false);
  final revisionResultPending = RestorableBool(false);
  final revisionOwner = RestorableStringN(null);
  final revisionOrigin = RestorableStringN(null);
  final savedDrafts = RestorableString('[]');
  final appealDecisionId = TextEditingController();
  final appealReason = TextEditingController();
  String message = '发表主题需要验证邮箱。';
  String appealMessage = '';
  bool publishingProof = false;
  bool publishingRevision = false;
  bool campusBadgeVisible = false;
  bool loadingMyPosts = false;
  bool openingNotification = false;
  bool savingProfile = false;
  bool changingBlock = false;
  bool submittingAppeal = false;
  int privateOperationEpoch = 0;
  int notificationOperation = 0;
  int loginOperation = 0;
  int myPostsRequestId = 0;
  int notificationsRequestId = 0;
  int reputationRequestId = 0;
  int safetyRequestId = 0;
  int reportsRequestId = 0;
  int proofOperation = 0;
  int revisionOperation = 0;
  List<Map<String, dynamic>> myTopics = const [];
  List<Map<String, dynamic>> myReplies = const [];
  List<Map<String, dynamic>> notifications = const [];
  List<Map<String, dynamic>> reputationEntries = const [];
  List<Map<String, dynamic>> safetyFeed = const [];
  List<Map<String, dynamic>> blockedUsers = const [];
  String safetyFeedState = 'idle';
  String blockedUsersState = 'idle';
  List<Map<String, dynamic>> myReports = const [];
  String myReportsState = 'idle';
  int? netPoints;
  String? trustLevel;

  @override
  String get restorationId => 'account-tab';

  @override
  void restoreState(RestorationBucket? oldBucket, bool initialRestore) {
    registerForRestoration(title, 'proof-title');
    registerForRestoration(body, 'proof-body');
    registerForRestoration(proofProblem, 'proof-problem');
    registerForRestoration(proofTopicKind, 'proof-topic-kind');
    registerForRestoration(proofProblemVersion, 'proof-problem-version');
    registerForRestoration(proofIntent, 'proof-intent');
    registerForRestoration(proofWasSubmitted, 'proof-submitted');
    registerForRestoration(proofResultPending, 'proof-result-pending');
    registerForRestoration(proofOwner, 'proof-owner');
    registerForRestoration(proofOrigin, 'proof-origin');
    registerForRestoration(revisionBody, 'revision-body');
    registerForRestoration(revisionTopicId, 'revision-topic-id');
    registerForRestoration(revisionExpectedVersion, 'revision-version');
    registerForRestoration(revisionIntent, 'revision-intent');
    registerForRestoration(revisionWasSubmitted, 'revision-submitted');
    registerForRestoration(revisionResultPending, 'revision-result-pending');
    registerForRestoration(revisionOwner, 'revision-owner');
    registerForRestoration(revisionOrigin, 'revision-origin');
    registerForRestoration(savedDrafts, 'saved-account-drafts');
    if (!proofProblemVersion.value) {
      if (title.value.text.isNotEmpty || body.value.text.isNotEmpty || proofResultPending.value || proofWasSubmitted.value) {
        proofProblem.value.text = 'Q-A';
      }
      proofProblemVersion.value = true;
    }
    final owner = _accountKey(widget.api?.user);
    if (owner != null && proofOwner.value == null && revisionOwner.value == null) {
      if (readSavedDrafts() == null) {
        message = '本机草稿记录无法读取，原记录已保留，请勿覆盖。';
        return;
      }
      if (!loadAccountDrafts(owner, widget.api!.origin)) {
        message = '本机草稿记录无法读取，原记录已保留，请勿覆盖。';
        return;
      }
    }
    if (owner != null && proofOwner.value == null) {
      proofOwner.value = owner;
      proofOrigin.value = widget.api?.origin;
    }
    if (owner != null && revisionOwner.value == null) {
      revisionOwner.value = owner;
      revisionOrigin.value = widget.api?.origin;
    }
  }

  String? get currentAccountKey => _accountKey(widget.api?.user);

  @override
  void initState() {
    super.initState();
    widget.api?.sessionInvalidations.addListener(onSessionInvalidated);
  }

  void onSessionInvalidated() {
    if (!mounted) return;
    setState(() {
      final saved = saveCurrentDrafts();
      proofOperation++;
      revisionOperation++;
      publishingProof = false;
      publishingRevision = false;
      clearPrivateData();
      nickname.clear();
      bio.clear();
      researchAreas.clear();
      campusBadgeVisible = false;
      if (saved) {
        clearProofDraft();
        clearRevisionDraft();
        proofOwner.value = null;
        revisionOwner.value = null;
        proofOrigin.value = null;
        revisionOrigin.value = null;
      }
      message = saved ? '登录已失效，请重新登录以恢复草稿。' : '登录已失效，本机草稿暂时无法整理，原内容已保留。';
    });
  }

  _AccountDiskSlot accountSlot(String kind) => kind == 'proof' ? accountProofDisk : accountRevisionDisk;

  String accountDiskKey(CommunityApi api, String owner, String kind) => jsonEncode([api.origin, owner, kind]);

  bool accountStorageReady(String kind) {
    final api = widget.api;
    final owner = currentAccountKey;
    final store = api?.accountDraftStore;
    if (store == null) return true;
    final slot = accountSlot(kind);
    return api?.token != null && owner != null && slot.key == accountDiskKey(api!, owner, kind) &&
        identical(slot.store, store) && !slot.loading && slot.error == null && slot.revision != null;
  }

  bool accountHasDraft(String kind) => kind == 'proof'
      ? title.value.text.isNotEmpty || body.value.text.isNotEmpty || proofProblem.value.text.isNotEmpty || proofTopicKind.value.isNotEmpty || proofResultPending.value || proofWasSubmitted.value
      : revisionTopicId.value >= 0 || revisionBody.value.text.isNotEmpty ||
          revisionResultPending.value || revisionWasSubmitted.value;

  Map<String, dynamic> accountDraftData(String kind) => kind == 'proof'
      ? {'title': title.value.text, 'body': body.value.text, 'problemUid': proofProblem.value.text, 'topicKind': proofTopicKind.value, 'intent': proofIntent.value,
          'pending': proofResultPending.value, 'submitted': proofWasSubmitted.value}
      : {'body': revisionBody.value.text, 'topicId': revisionTopicId.value,
          'version': revisionExpectedVersion.value, 'intent': revisionIntent.value,
          'pending': revisionResultPending.value, 'submitted': revisionWasSubmitted.value};

  void applyAccountDraft(String kind, Map<String, dynamic> data) {
    if (kind == 'proof') {
      title.value.text = data['title'] as String;
      body.value.text = data['body'] as String;
      proofProblem.value.text = data['problemUid'] as String? ?? 'Q-A';
      proofTopicKind.value = data['topicKind'] as String? ?? '';
      proofIntent.value = data['intent'] as String;
      proofResultPending.value = data['pending'] as bool;
      proofWasSubmitted.value = data['submitted'] as bool;
    } else {
      revisionBody.value.text = data['body'] as String;
      revisionTopicId.value = data['topicId'] as int;
      revisionExpectedVersion.value = data['version'] as int;
      revisionIntent.value = data['intent'] as String;
      revisionResultPending.value = data['pending'] as bool;
      revisionWasSubmitted.value = data['submitted'] as bool;
    }
  }

  Future<bool> saveAccountDraft(String kind, {Map<String, dynamic>? draftOverride}) async {
    final api = widget.api;
    final owner = currentAccountKey;
    final store = api?.accountDraftStore;
    if (store == null) return true;
    if (api?.token == null || owner == null || !accountStorageReady(kind) ||
        (kind == 'proof' ? !canUseProofDraft : !canUseRevisionDraft)) {
      return false;
    }
    final slot = accountSlot(kind);
    final key = accountDiskKey(api!, owner, kind);
    setState(() => slot.writes++);
    final future = store.save(api.origin, owner, kind, draftOverride ?? accountDraftData(kind), expected: slot.revision!);
    slot.revision = future;
    try {
      await future;
      return true;
    } catch (error) {
      if (mounted && slot.key == key && identical(slot.store, store)) {
        setState(() {
          slot.error = error;
          message = '草稿未能安全保存，请检查本机存储后重试。';
        });
      }
      return false;
    } finally {
      if (mounted) setState(() => slot.writes--);
    }
  }

  void scheduleAccountDiskLoad(String kind, CommunityApi api, String owner) {
    final store = api.accountDraftStore;
    final slot = accountSlot(kind);
    if (store == null || slot.scheduled) return;
    slot.scheduled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      slot.scheduled = false;
      if (!mounted || !identical(widget.api, api) || api.token == null ||
          _accountKey(api.user) != owner || (kind == 'proof' ? !canUseProofDraft : !canUseRevisionDraft)) {
        return;
      }
      final key = accountDiskKey(api, owner, kind);
      if (slot.key == key && identical(slot.store, store)) return;
      final epoch = ++slot.epoch;
      setState(() {
        slot.key = key;
        slot.store = store;
        slot.loading = true;
        slot.error = null;
        slot.revision = null;
      });
      store.load(api.origin, owner, kind).then((snapshot) {
        if (!mounted || slot.epoch != epoch) return;
        if (!identical(widget.api, api) || api.token == null || _accountKey(api.user) != owner ||
            (kind == 'proof' ? !canUseProofDraft : !canUseRevisionDraft)) {
          setState(() { slot.loading = false; slot.key = null; });
          return;
        }
        final data = snapshot.data;
        final local = accountHasDraft(kind);
        final currentIntent = kind == 'proof' ? proofIntent.value : revisionIntent.value;
        if (data != null && local && data['intent'] != currentIntent) {
          setState(() {
            slot.loading = false;
            slot.error = StateError('草稿冲突');
            message = '本机存在另一份草稿，原记录已保留。';
          });
          return;
        }
        setState(() {
          slot.revision = Future.value(snapshot.revision);
          slot.loading = false;
          if (data != null && (!local || data['pending'] == true || data['submitted'] == true)) {
            applyAccountDraft(kind, data);
          }
        });
        if (local && (data == null || (data['pending'] != true && data['submitted'] != true))) {
          saveAccountDraft(kind);
        }
      }, onError: (Object error, StackTrace stack) {
        if (!mounted || slot.epoch != epoch) return;
        if (!identical(widget.api, api) || api.token == null || _accountKey(api.user) != owner) {
          setState(() { slot.loading = false; slot.key = null; });
          return;
        }
        setState(() {
          slot.loading = false;
          slot.error = error;
          message = '本机草稿无法读取，原记录已保留。';
        });
      });
    });
  }

  Future<bool> canLeaveAccount() async {
    if (accountProofDisk.writes > 0 || accountRevisionDisk.writes > 0 ||
        accountProofDisk.loading || accountRevisionDisk.loading ||
        accountProofDisk.scheduled || accountRevisionDisk.scheduled) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('正在读取或保存草稿，请稍候再切换。')));
      return false;
    }
    if ((accountProofDisk.error == null || !accountHasDraft('proof')) &&
        (accountRevisionDisk.error == null || !accountHasDraft('revision'))) {
      return true;
    }
    final api = widget.api;
    final token = api?.token;
    final owner = currentAccountKey;
    final proof = jsonEncode(accountDraftData('proof'));
    final revision = jsonEncode(accountDraftData('revision'));
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('草稿尚未保存'),
        content: const Text('切换页面可能丢失当前草稿。你可以先复制内容或重试保存。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('继续编辑')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('仍要离开')),
        ],
      ),
    );
    return mounted && confirmed == true && identical(widget.api, api) && api?.token == token &&
        currentAccountKey == owner && jsonEncode(accountDraftData('proof')) == proof &&
        jsonEncode(accountDraftData('revision')) == revision;
  }

  Future<void> discardAccountDisk(String kind) async {
    final api = widget.api;
    final owner = currentAccountKey;
    final token = api?.token;
    final store = api?.accountDraftStore;
    if (api == null || owner == null || token == null || store == null) return;
    final slot = accountSlot(kind);
    final epoch = slot.epoch;
    final active = jsonEncode(accountDraftData(kind));
    try {
      final fingerprint = await store.fingerprint(api.origin, owner, kind);
      if (!mounted || fingerprint == null || !identical(widget.api, api) || api.token != token ||
          currentAccountKey != owner || slot.epoch != epoch) {
        return;
      }
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: Text(kind == 'proof' ? '清除本机主题记录？' : '清除本机修订记录？'),
          content: const Text('清除后无法恢复该记录；如果曾提交，请先确认服务器上的结果。'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
            TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认清除')),
          ],
        ),
      );
      if (!mounted || confirmed != true || !identical(widget.api, api) || api.token != token ||
          currentAccountKey != owner || slot.epoch != epoch || jsonEncode(accountDraftData(kind)) != active) {
        return;
      }
      final removed = await store.discard(api.origin, owner, kind, expected: Future.value(fingerprint));
      if (!mounted || !identical(widget.api, api) || api.token != token ||
          currentAccountKey != owner || slot.epoch != epoch) {
        return;
      }
      setState(() {
        if (removed) {
          slot.key = null;
          slot.error = null;
          message = '本机记录已清除，正在重新读取。';
        } else {
          message = '本机记录已变化，请重新检查后再清除。';
        }
      });
    } catch (_) {
      if (mounted && identical(widget.api, api) && api.token == token && currentAccountKey == owner) {
        setState(() => message = '本机记录未能清除，请检查应用存储。');
      }
    }
  }

  Widget accountDiskStatus(String kind) {
    final slot = accountSlot(kind);
    final name = kind == 'proof' ? '主题' : '修订';
    if (slot.error == null) return ListTile(title: Text('正在读取本机$name 草稿…'));
    return Column(children: [
      ListTile(
        title: Text('本机$name 草稿无法安全读取或保存，原记录已保留。'),
        trailing: TextButton(
          onPressed: () => setState(() { slot.key = null; slot.error = null; }),
          child: const Text('重试'),
        ),
      ),
      ListTile(
        key: Key('discard-account-disk-$kind'),
        title: Text('清除本机$name 记录'),
        onTap: () => discardAccountDisk(kind),
      ),
    ]);
  }

  bool get canUseProofDraft =>
      currentAccountKey != null && currentAccountKey == proofOwner.value &&
      proofOrigin.value == widget.api?.origin && !widget.api!.accountClosedLocally(currentAccountKey);

  bool get canUseRevisionDraft =>
      currentAccountKey != null && currentAccountKey == revisionOwner.value &&
      revisionOrigin.value == widget.api?.origin && !widget.api!.accountClosedLocally(currentAccountKey);

  List<Map<String, dynamic>>? readSavedDrafts() {
    try {
      final value = jsonDecode(savedDrafts.value);
      if (value is! List || value.any((item) => item is! Map<String, dynamic>)) return null;
      final records = value.cast<Map<String, dynamic>>();
      for (final record in records) {
        if (record['owner'] is! String || (record['origin'] != null && record['origin'] is! String)) {
          return null;
        }
        final proof = record['proof'];
        final revision = record['revision'];
        if (proof == null && revision == null) return null;
        if (proof != null && (proof is! Map<String, dynamic> ||
            proof['title'] is! String || proof['body'] is! String || proof['intent'] is! String ||
            proof['pending'] is! bool || proof['submitted'] is! bool ||
            (proof.containsKey('problemUid') && proof['problemUid'] is! String) ||
            (proof.containsKey('topicKind') && proof['topicKind'] is! String))) {
          return null;
        }
        if (revision != null && (revision is! Map<String, dynamic> ||
            revision['body'] is! String || revision['topicId'] is! int || revision['version'] is! int ||
            revision['intent'] is! String || revision['pending'] is! bool || revision['submitted'] is! bool)) {
          return null;
        }
      }
      return records;
    } catch (_) {
      return null;
    }
  }

  bool saveCurrentDrafts() {
    final records = readSavedDrafts();
    if (records == null) return false;
    void save(String? owner, String? server, String kind, Map<String, dynamic> draft) {
      if (owner == null) return;
      final index = records.indexWhere((entry) => entry['owner'] == owner && entry['origin'] == server);
      final record = index < 0 ? <String, dynamic>{'owner': owner, 'origin': server} : Map<String, dynamic>.of(records[index]);
      record[kind] = draft;
      if (index < 0) {
        records.add(record);
      } else {
        records[index] = record;
      }
    }
    if (title.value.text.isNotEmpty || body.value.text.isNotEmpty || proofProblem.value.text.isNotEmpty || proofTopicKind.value.isNotEmpty || proofResultPending.value) {
      save(proofOwner.value, proofOrigin.value, 'proof', {
        'title': title.value.text, 'body': body.value.text, 'problemUid': proofProblem.value.text, 'topicKind': proofTopicKind.value, 'intent': proofIntent.value,
        'pending': proofResultPending.value, 'submitted': proofWasSubmitted.value,
      });
    }
    if (revisionTopicId.value >= 0 || revisionBody.value.text.isNotEmpty || revisionResultPending.value) {
      save(revisionOwner.value, revisionOrigin.value, 'revision', {
        'body': revisionBody.value.text, 'topicId': revisionTopicId.value,
        'version': revisionExpectedVersion.value, 'intent': revisionIntent.value,
        'pending': revisionResultPending.value, 'submitted': revisionWasSubmitted.value,
      });
    }
    savedDrafts.value = jsonEncode(records);
    return true;
  }

  bool loadAccountDrafts(String owner, String server) {
    final records = readSavedDrafts()!;
    final index = records.indexWhere((entry) => entry['owner'] == owner && entry['origin'] == server);
    final entry = index < 0 ? null : records[index];
    final proof = entry?['proof'];
    final revision = entry?['revision'];
    if (proof != null && (proof is! Map<String, dynamic> ||
        proof['title'] is! String || proof['body'] is! String || proof['intent'] is! String ||
        proof['pending'] is! bool || proof['submitted'] is! bool ||
        (proof.containsKey('problemUid') && proof['problemUid'] is! String) ||
        (proof.containsKey('topicKind') && proof['topicKind'] is! String))) {
      return false;
    }
    if (revision != null && (revision is! Map<String, dynamic> ||
        revision['body'] is! String || revision['topicId'] is! int || revision['version'] is! int ||
        revision['intent'] is! String || revision['pending'] is! bool || revision['submitted'] is! bool)) {
      return false;
    }
    clearProofDraft();
    clearRevisionDraft();
    proofOwner.value = owner;
    revisionOwner.value = owner;
    proofOrigin.value = server;
    revisionOrigin.value = server;
    if (index < 0) return true;
    records.removeAt(index);
    if (proof is Map<String, dynamic>) {
      title.value.text = proof['title'] as String? ?? '';
      body.value.text = proof['body'] as String? ?? '';
      proofProblem.value.text = proof['problemUid'] as String? ?? 'Q-A';
      proofTopicKind.value = proof['topicKind'] as String? ?? '';
      proofIntent.value = proof['intent'] as String? ?? _newProofIntent();
      proofResultPending.value = proof['pending'] == true;
      proofWasSubmitted.value = proof['submitted'] == true;
    }
    if (revision is Map<String, dynamic>) {
      revisionBody.value.text = revision['body'] as String? ?? '';
      revisionTopicId.value = revision['topicId'] as int? ?? -1;
      revisionExpectedVersion.value = revision['version'] as int? ?? 0;
      revisionIntent.value = revision['intent'] as String? ?? _newRevisionIntent();
      revisionResultPending.value = revision['pending'] == true;
      revisionWasSubmitted.value = revision['submitted'] == true;
    }
    savedDrafts.value = jsonEncode(records);
    return true;
  }

  Future<void> restoreLegacyDrafts() async {
    final api = widget.api;
    final owner = currentAccountKey;
    final token = api?.token;
    if (api == null || token == null || owner == null) return;
    if (!accountStorageReady('proof') || !accountStorageReady('revision')) {
      setState(() => message = '请等待本机草稿读取完成，或先解决存储错误。');
      return;
    }
    final snapshot = savedDrafts.value;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('恢复旧版草稿？'),
        content: const Text('旧版未记录服务地址。请确认当前账号和服务就是原来的归属。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认恢复')),
        ],
      ),
    );
    if (!mounted || confirmed != true || !identical(widget.api, api) || api.token != token ||
        _accountKey(api.user) != owner || savedDrafts.value != snapshot ||
        !accountStorageReady('proof') || !accountStorageReady('revision')) {
      return;
    }
    final records = readSavedDrafts();
    if (records == null) {
      setState(() => message = '本机草稿记录无法读取，原记录已保留。');
      return;
    }
    final index = records.indexWhere((entry) => entry['owner'] == owner && entry['origin'] == null);
    if (index < 0) return;
    if (title.value.text.isNotEmpty || body.value.text.isNotEmpty || proofProblem.value.text.isNotEmpty || proofTopicKind.value.isNotEmpty || proofResultPending.value ||
        revisionBody.value.text.isNotEmpty || revisionTopicId.value >= 0 || revisionResultPending.value ||
        records.any((entry) => entry['owner'] == owner && entry['origin'] == api.origin)) {
      setState(() => message = '当前已有草稿，请先处理当前草稿，再恢复旧版草稿。');
      return;
    }
    setState(() {
      records[index] = {...records[index], 'origin': api.origin};
      savedDrafts.value = jsonEncode(records);
      message = loadAccountDrafts(owner, api.origin)
          ? '旧版草稿已恢复。'
          : '旧版草稿记录无法读取，原记录已保留。';
    });
    if (accountHasDraft('proof')) saveAccountDraft('proof');
    if (accountHasDraft('revision')) saveAccountDraft('revision');
  }

  Future<void> discardSavedDrafts() async {
    final api = widget.api;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    final snapshot = savedDrafts.value;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('清除本机待恢复草稿？'),
        content: const Text('清除后无法恢复这些未发表的草稿。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认清除')),
        ],
      ),
    );
    if (!mounted || confirmed != true || !identical(widget.api, api) || api?.token != token ||
        _accountKey(api?.user) != owner || savedDrafts.value != snapshot) {
      return;
    }
    setState(() {
      savedDrafts.value = '[]';
      message = '本机待恢复草稿已清除。';
    });
  }

  void clearProofDraft() {
    title.value.clear();
    body.value.clear();
    proofProblem.value.clear();
    proofTopicKind.value = '';
    proofIntent.value = _newProofIntent();
    proofWasSubmitted.value = false;
    proofResultPending.value = false;
  }

  void clearRevisionDraft() {
    revisionBody.value.clear();
    revisionTopicId.value = -1;
    revisionExpectedVersion.value = 0;
    revisionIntent.value = _newRevisionIntent();
    revisionWasSubmitted.value = false;
    revisionResultPending.value = false;
  }

  void invalidatePrivateOperations() {
    privateOperationEpoch++;
    notificationOperation++;
    myPostsRequestId++;
    notificationsRequestId++;
    reputationRequestId++;
    safetyRequestId++;
    reportsRequestId++;
    openingNotification = false;
    savingProfile = false;
    changingBlock = false;
    submittingAppeal = false;
    loadingMyPosts = false;
  }

  void clearPrivateData() {
    invalidatePrivateOperations();
    myTopics = const [];
    myReplies = const [];
    notifications = const [];
    reputationEntries = const [];
    safetyFeed = const [];
    blockedUsers = const [];
    safetyFeedState = 'idle';
    blockedUsersState = 'idle';
    myReports = const [];
    myReportsState = 'idle';
    netPoints = null;
    trustLevel = null;
    appealDecisionId.clear();
    appealReason.clear();
    appealMessage = '';
    blockHandle.clear();
  }

  bool currentPrivateSession(CommunityApi api, String? token, String? owner, int epoch) =>
      mounted && identical(widget.api, api) && token != null && owner != null &&
      api.token == token && _accountKey(api.user) == owner &&
      !api.accountClosedLocally(owner) && privateOperationEpoch == epoch;

  @override
  void didUpdateWidget(covariant AccountTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.api, widget.api)) {
      oldWidget.api?.sessionInvalidations.removeListener(onSessionInvalidated);
      widget.api?.sessionInvalidations.addListener(onSessionInvalidated);
      loginOperation++;
      proofOperation++;
      revisionOperation++;
      publishingProof = false;
      publishingRevision = false;
      clearPrivateData();
      nickname.clear();
      bio.clear();
      researchAreas.clear();
      email.clear();
      password.clear();
      confirmation.clear();
      message = '服务已变化，请登录后继续。';
    }
  }

  @override
  void dispose() {
    widget.api?.sessionInvalidations.removeListener(onSessionInvalidated);
    email.dispose();
    password.dispose();
    nickname.dispose();
    bio.dispose();
    researchAreas.dispose();
    blockHandle.dispose();
    confirmation.dispose();
    appealDecisionId.dispose();
    appealReason.dispose();
    title.dispose();
    body.dispose();
    proofProblem.dispose();
    proofTopicKind.dispose();
    proofProblemVersion.dispose();
    proofIntent.dispose();
    proofWasSubmitted.dispose();
    proofResultPending.dispose();
    proofOwner.dispose();
    proofOrigin.dispose();
    revisionBody.dispose();
    revisionTopicId.dispose();
    revisionExpectedVersion.dispose();
    revisionIntent.dispose();
    revisionWasSubmitted.dispose();
    revisionResultPending.dispose();
    revisionOwner.dispose();
    revisionOrigin.dispose();
    savedDrafts.dispose();
    super.dispose();
  }

  Future<void> login() async {
    final api = widget.api;
    if (api == null) return;
    if (!await canLeaveAccount() || !mounted || !identical(widget.api, api)) return;
    final previousOwner = _accountKey(api.user);
    final previousToken = api.token;
    final operation = ++loginOperation;
    try {
      final result = await api.login(email.text.trim(), password.text);
      if (!mounted || !identical(widget.api, api) || loginOperation != operation || api.token != result['token']) return;
      final user = result['user'] as Map<String, dynamic>;
      final accountKey = _accountKey(user);
      if (accountKey == null) {
        setState(() => message = '登录信息缺少账号标识，请重试。');
        return;
      }
      if (api.accountClosedLocally(accountKey)) {
        setState(() => message = '账号已注销，请重新验证登录状态。');
        return;
      }
      nickname.text = user['nickname'] as String? ?? '';
      bio.text = user['bio'] as String? ?? '';
      researchAreas.text = ((user['researchAreas'] as List?) ?? const []).join(
        '、',
      );
      setState(() {
        if (previousOwner != accountKey) {
          clearPrivateData();
        } else {
          invalidatePrivateOperations();
        }
        if ((proofOwner.value != null && (proofOwner.value != accountKey || proofOrigin.value != api.origin)) ||
            (revisionOwner.value != null && (revisionOwner.value != accountKey || revisionOrigin.value != api.origin))) {
          if (!saveCurrentDrafts() || !loadAccountDrafts(accountKey, api.origin)) {
            clearPrivateData();
            message = '本机草稿记录无法读取，原草稿已保留，请勿覆盖。';
            return;
          }
          proofOperation++;
          revisionOperation++;
          publishingProof = false;
          publishingRevision = false;
          clearPrivateData();
        } else if (proofOwner.value == null && revisionOwner.value == null) {
          if (readSavedDrafts() == null || !loadAccountDrafts(accountKey, api.origin)) {
            message = '本机草稿记录无法读取，原草稿已保留，请勿覆盖。';
            return;
          }
        }
        proofOwner.value = accountKey;
        revisionOwner.value = accountKey;
        proofOrigin.value = api.origin;
        revisionOrigin.value = api.origin;
        campusBadgeVisible = user['campusBadgeVisible'] == true;
        message = proofResultPending.value
            ? '上次主题提交结果未确认，重试前会先查询。'
            : '${user['handle']} ${user['forumUserId']}';
      });
      await loadNotifications();
      if (!mounted || !identical(widget.api, api) || loginOperation != operation || api.token != result['token']) return;
      await loadMyPosts(showMessage: false);
    } on ApiException catch (error) {
      if (mounted && identical(widget.api, api) && loginOperation == operation &&
          api.token == previousToken && _accountKey(api.user) == previousOwner) {
        setState(() => message = error.message);
      }
    }
  }

  Future<void> saveProfile() async {
    if (savingProfile) return;
    final api = widget.api;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    if (api == null || token == null || owner == null) {
      setState(() => message = '请先登录。');
      return;
    }
    final epoch = privateOperationEpoch;
    bool current() => currentPrivateSession(api, token, owner, epoch);
    setState(() => savingProfile = true);
    try {
      final areas = researchAreas.text
          .split(RegExp(r'[、,，]'))
          .map((item) => item.trim())
          .where((item) => item.isNotEmpty)
          .toList();
      final result = await api.updateProfile(
        nickname: nickname.text.trim(),
        bio: bio.text,
        researchAreas: areas,
        campusBadgeVisible: campusBadgeVisible,
      );
      if (current()) setState(() => message = '公开资料已更新。校内标识 ${result['campusBadge']}');
    } on ApiException catch (error) {
      if (current()) setState(() => message = error.message);
    } finally {
      if (mounted && privateOperationEpoch == epoch) setState(() => savingProfile = false);
    }
  }

  Future<void> loadNotifications() async {
    final api = widget.api;
    if (api == null || api.token == null) {
      setState(() => message = '请先登录。');
      return;
    }
    final token = api.token;
    final owner = _accountKey(api.user);
    final requestId = ++notificationsRequestId;
    bool current() => mounted && notificationsRequestId == requestId &&
        api.token == token && _accountKey(api.user) == owner;
    try {
      final result = await api.getMine('/api/v1/me/notifications');
      if (!current()) return;
      setState(() {
        notifications = (result['items'] as List).cast<Map<String, dynamic>>();
        message = notifications.isEmpty
            ? '还没有通知。'
            : '通知 ${notifications.length} 条';
      });
    } on ApiException catch (error) {
      if (current()) setState(() => message = error.message);
    }
  }

  Future<void> loadMyPosts({bool showMessage = true}) async {
    final api = widget.api;
    if (api == null || api.token == null) {
      if (showMessage) setState(() => message = '请先登录。');
      return;
    }
    final token = api.token;
    final owner = _accountKey(api.user);
    final requestId = ++myPostsRequestId;
    bool current() => mounted && requestId == myPostsRequestId &&
        api.token == token && _accountKey(api.user) == owner;
    void finishStale() {
      if (mounted && requestId == myPostsRequestId) {
        setState(() => loadingMyPosts = false);
      }
    }
    setState(() => loadingMyPosts = true);
    try {
      final result = await api.getMyPosts();
      if (!current()) {
        finishStale();
        return;
      }
      final topics = ((result['topics'] as List?) ?? const [])
          .cast<Map<String, dynamic>>();
      final replies = ((result['replies'] as List?) ?? const [])
          .cast<Map<String, dynamic>>();
      setState(() {
        myTopics = topics;
        myReplies = replies;
        loadingMyPosts = false;
        if (showMessage) {
          message = topics.isEmpty ? '还没有发布主题。' : '本人发布 ${topics.length} 条';
        }
      });
    } on ApiException catch (error) {
      if (!current()) {
        finishStale();
        return;
      }
      setState(() {
        loadingMyPosts = false;
        if (showMessage) message = error.message;
      });
    }
  }

  void openRevision(Map<String, dynamic> topic) {
    if (!accountStorageReady('revision')) {
      setState(() => message = '请等待本机修订草稿读取完成，或先解决存储错误。');
      return;
    }
    if (revisionResultPending.value || publishingRevision) {
      setState(() => message = '请先确认上一次修订结果，再切换稿件。');
      return;
    }
    final sourceMarkdown = topic['sourceMarkdown'] as String?;
    final topicId = topic['topicId'] as int?;
    final version = topic['version'] as int?;
    if (sourceMarkdown == null || topicId == null || version == null) {
      setState(() => message = '暂时无法读取这份退回稿，请刷新本人发布列表。');
      return;
    }
    if (revisionTopicId.value >= 0 && !revisionWasSubmitted.value) {
      setState(() => message = revisionTopicId.value == topicId
          ? '请继续编辑当前修订草稿。'
          : '已有修订草稿，请先提交或放弃当前草稿。');
      return;
    }
    setState(() {
      revisionBody.value.text = sourceMarkdown;
      revisionTopicId.value = topicId;
      revisionExpectedVersion.value = version;
      revisionIntent.value = _newRevisionIntent();
      revisionWasSubmitted.value = false;
      revisionResultPending.value = false;
      revisionOwner.value = currentAccountKey;
      message = '已载入退回稿。补充内容后重新提交审核。';
    });
    saveAccountDraft('revision');
  }

  Future<void> discardRevisionDraft() async {
    final api = widget.api;
    final owner = currentAccountKey;
    final token = api?.token;
    if (api == null || owner == null || token == null || !canUseRevisionDraft ||
        revisionResultPending.value || publishingRevision || accountRevisionDisk.writes > 0 ||
        !accountStorageReady('revision')) {
      return;
    }
    final snapshot = jsonEncode(accountDraftData('revision'));
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('放弃当前修订草稿？'),
        content: const Text('放弃后，本机的未提交修订内容无法恢复。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('取消')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认放弃')),
        ],
      ),
    );
    if (!mounted || confirmed != true || !identical(widget.api, api) || api.token != token ||
        currentAccountKey != owner || jsonEncode(accountDraftData('revision')) != snapshot ||
        accountRevisionDisk.writes > 0 || !accountStorageReady('revision')) {
      return;
    }
    final store = api.accountDraftStore;
    if (store != null) {
      final slot = accountRevisionDisk;
      setState(() => slot.writes++);
      try {
        final removed = await store.discard(api.origin, owner, 'revision', expected: slot.revision!);
        if (!mounted || !identical(widget.api, api) || api.token != token ||
            currentAccountKey != owner || jsonEncode(accountDraftData('revision')) != snapshot) {
          return;
        }
        if (!removed) {
          setState(() { slot.error = StateError('修订草稿已变化'); message = '本机修订草稿已变化，原记录已保留。'; });
          return;
        }
        setState(() { slot.key = null; slot.error = null; });
      } catch (error) {
        if (mounted && identical(widget.api, api) && api.token == token && currentAccountKey == owner) {
          setState(() { slot.error = error; message = '未能放弃本机修订草稿，原记录已保留。'; });
        }
        return;
      } finally {
        if (mounted) setState(() => slot.writes--);
      }
    }
    if (!mounted || !identical(widget.api, api) || api.token != token || currentAccountKey != owner) return;
    setState(() {
      clearRevisionDraft();
      message = '已放弃当前修订草稿。';
    });
  }

  Future<void> recoverRevisionEdit() async {
    final api = widget.api;
    final owner = revisionOwner.value;
    final token = api?.token;
    if (revisionRecoveryOpen || publishingRevision || !revisionResultPending.value || revisionWasSubmitted.value ||
        api == null || owner == null || token == null || !canUseRevisionDraft || !accountStorageReady('revision')) {
      return;
    }
    final origin = api.origin;
    final topicId = revisionTopicId.value;
    final version = revisionExpectedVersion.value;
    final intent = revisionIntent.value;
    final body = revisionBody.value.text;
    final operation = revisionOperation;
    bool current() => mounted && (ModalRoute.of(context)?.isCurrent ?? true) && identical(widget.api, api) &&
        api.token == token && api.origin == origin && _accountKey(api.user) == owner &&
        !api.accountClosedLocally(owner) && revisionOwner.value == owner && revisionOrigin.value == origin &&
        revisionOperation == operation && revisionResultPending.value && !revisionWasSubmitted.value &&
        revisionIntent.value == intent && revisionTopicId.value == topicId &&
        revisionExpectedVersion.value == version && revisionBody.value.text == body;
    revisionRecoveryOpen = true;
    final confirmed = await _confirmPendingEdit(context);
    revisionRecoveryOpen = false;
    if (confirmed != true || !current() || publishingRevision) return;
    final nextIntent = _newRevisionIntent();
    setState(() => publishingRevision = true);
    final saved = await saveAccountDraft('revision', draftOverride: {
      'body': body, 'topicId': topicId, 'version': version,
      'intent': nextIntent, 'pending': false, 'submitted': false,
    });
    if (!mounted) return;
    if (current() && saved) {
      setState(() {
        revisionIntent.value = nextIntent;
        revisionResultPending.value = false;
        message = '正文已保留，请核对后再提交。';
      });
    }
    if (revisionOperation == operation) setState(() => publishingRevision = false);
  }

  Future<void> submitRevision() async {
    if (publishingRevision || revisionWasSubmitted.value) return;
    final api = widget.api;
    final topicId = revisionTopicId.value;
    if (api == null || api.token == null || !canUseRevisionDraft) {
      setState(() => message = '请先登录后再修订退回稿。');
      return;
    }
    if (!accountStorageReady('revision')) {
      setState(() => message = '请等待本机修订草稿读取完成，或先解决存储错误。');
      return;
    }
    if (topicId < 0 || revisionExpectedVersion.value < 1) {
      setState(() => message = '请从本人发布列表选择一份退回稿。');
      return;
    }

    final requestToken = api.token;
    final requestOwner = revisionOwner.value;
    final operation = ++revisionOperation;
    bool current() => mounted && identical(widget.api, api) && api.token == requestToken &&
        _accountKey(api.user) == requestOwner && !api.accountClosedLocally(requestOwner) && revisionOwner.value == requestOwner &&
        revisionOrigin.value == api.origin && revisionOperation == operation;
    final recoveringUnknown = revisionResultPending.value;
    var checkingStatus = recoveringUnknown;
    var statusNotFound = false;
    setState(() {
      publishingRevision = true;
      revisionResultPending.value = true;
      message = '正在提交修订…';
    });
    final saved = await saveAccountDraft('revision');
    if (!current()) {
      if (mounted && revisionOperation == operation) setState(() => publishingRevision = false);
      return;
    }
    if (!saved) {
      setState(() {
        revisionResultPending.value = recoveringUnknown;
        publishingRevision = false;
        message = '草稿未能安全保存，请检查本机存储后重试。';
      });
      return;
    }
    try {
      if (recoveringUnknown) {
        final status = await api.submissionStatus(
          kind: 'revision',
          intentId: revisionIntent.value,
        );
        checkingStatus = false;
        if (!current()) return;
        if (status['found'] == true) {
          if (status['topicId'] != topicId) {
            throw const FormatException('修订回执的主题不一致。');
          }
          final state = status['state'];
          setState(() {
            revisionWasSubmitted.value = true;
            revisionResultPending.value = false;
            message = '主题 ${status['topicId']} 当前状态：${_submissionStateLabel(state)}。';
          });
          saveAccountDraft('revision');
          await loadMyPosts(showMessage: false);
          return;
        }
        if (status['found'] != false) {
          throw const FormatException('修订状态无法识别。');
        }
        statusNotFound = true;
      }

      final result = await api.reviseTopic(
        topicId: topicId,
        expectedVersion: revisionExpectedVersion.value,
        sourceMarkdown: revisionBody.value.text.trim(),
        intentId: revisionIntent.value,
      );
      if (!current()) return;
      if (result['topicId'] != topicId) {
        throw const FormatException('修订回执的主题不一致。');
      }
      setState(() {
        revisionWasSubmitted.value = true;
        revisionResultPending.value = false;
        message = '主题 ${result['topicId']} ${_submissionStateLabel(result['state'])}。';
      });
      saveAccountDraft('revision');
      await loadMyPosts(showMessage: false);
    } on ApiException catch (error) {
      if (!current()) return;
      final versionConflict = recoveringUnknown &&
          statusNotFound &&
          error.status == 409 &&
          error.code == 'version_conflict';
      setState(() {
        if (versionConflict ||
            (!checkingStatus &&
                error.status >= 400 &&
                error.status < 500 &&
                error.status != 409)) {
          revisionResultPending.value = false;
        }
        message = versionConflict
            ? '稿件版本已变化。请刷新本人发布列表后重新打开修订。'
            : error.message;
      });
      saveAccountDraft('revision');
    } catch (_) {
      if (current()) {
        setState(() => message = '修订结果尚未确认。保持内容不变后重试。');
      }
    } finally {
      if (mounted && revisionOperation == operation) setState(() => publishingRevision = false);
    }
  }

  Future<void> openNotification(Map<String, dynamic> item) async {
    final api = widget.api;
    if (api == null || api.token == null || openingNotification) return;
    final id = item['id'];
    if (id is! String || !RegExp(r'^[A-Za-z0-9_-]{1,80}$').hasMatch(id) ||
        notifications.where((notice) => notice['id'] == id).length != 1) {
      return;
    }
    final token = api.token;
    final owner = _accountKey(api.user);
    if (owner == null) return;
    final epoch = privateOperationEpoch;
    final operation = ++notificationOperation;
    bool current() => notificationOperation == operation && currentPrivateSession(api, token, owner, epoch);
    setState(() => openingNotification = true);
    try {
      final receipt = await api.markNotificationRead(id);
      if (!current()) return;
      if (receipt['id'] != id || receipt['read'] != true) {
        setState(() => message = '通知已读状态尚未确认，请检查网络后重试。');
        return;
      }
      final matches = notifications.where((notice) => notice['id'] == id).toList();
      notificationsRequestId++;
      setState(() {
        notifications = notifications.map((notice) => notice['id'] == id ? {...notice, 'read': true} : notice).toList();
      });
      if (matches.length != 1) {
        setState(() => message = '通知已读，但通知列表已变化，请刷新后重试。');
        return;
      }
      final topicId = matches.single['topicId'];
      final postNumber = matches.single['postNumber'];
      if (topicId is int && topicId > 0 && postNumber is int && postNumber > 0) {
        if (!mounted) return;
        openDiscussion(context, CommunityScope.of(context).bundle, topicId, postNumber, api: api);
      } else {
        setState(() => message = topicId == null && postNumber == null ? '通知已读。' : '通知已读，但目标楼层无法识别。');
      }
    } on ApiException {
      if (current()) setState(() => message = '通知已读状态尚未确认，请检查网络后重试。');
    } catch (_) {
      if (current()) setState(() => message = '通知已读状态尚未确认，请检查网络后重试。');
    } finally {
      if (mounted && notificationOperation == operation) setState(() => openingNotification = false);
    }
  }

  Future<void> publish() async {
    if (publishingProof || proofWasSubmitted.value) return;
    final api = widget.api;
    if (api == null || api.token == null || !canUseProofDraft) {
      setState(() => message = '请先登录后再发表主题。');
      return;
    }
    if (!accountStorageReady('proof')) {
      setState(() => message = '请等待本机主题草稿读取完成，或先解决存储错误。');
      return;
    }
    if (!{'', 'discussion', 'proof_attempt', 'new_question'}.contains(proofTopicKind.value)) {
      setState(() => message = '草稿中的主题类型无法识别，请先选择有效类型。');
      return;
    }
    final requestToken = api.token;
    final requestOwner = proofOwner.value;
    final operation = ++proofOperation;
    bool current() => mounted && identical(widget.api, api) && api.token == requestToken &&
        _accountKey(api.user) == requestOwner && !api.accountClosedLocally(requestOwner) && proofOwner.value == requestOwner &&
        proofOrigin.value == api.origin && proofOperation == operation;
    final recoveringUnknown = proofResultPending.value;
    setState(() {
      publishingProof = true;
      proofResultPending.value = true;
      message = '提交中…';
    });
    final saved = await saveAccountDraft('proof');
    if (!current()) {
      if (mounted && proofOperation == operation) setState(() => publishingProof = false);
      return;
    }
    if (!saved) {
      setState(() {
        proofResultPending.value = recoveringUnknown;
        publishingProof = false;
        message = '草稿未能安全保存，请检查本机存储后重试。';
      });
      return;
    }
    var checkingStatus = recoveringUnknown;
    var checkingCapability = false;
    try {
      if (recoveringUnknown) {
        final status = await api.submissionStatus(
          kind: 'topic',
          intentId: proofIntent.value,
        );
        checkingStatus = false;
        if (!current()) return;
        if (status['found'] == true) {
          if (proofTopicKind.value.isNotEmpty && status['topicKind'] != proofTopicKind.value) {
            throw const FormatException('回执未确认所选主题类型，请先在我的发表核对。');
          }
          setState(() {
            message = '主题 ${status['topicId']} ${status['state']}';
            proofWasSubmitted.value = true;
            proofResultPending.value = false;
          });
          saveAccountDraft('proof');
          return;
        }
        if (status['found'] != false) {
          throw const FormatException('提交状态无法识别。');
        }
      }
      if (proofTopicKind.value.isNotEmpty) {
        checkingCapability = true;
        final capability = await api.getPublic('/api/v1/capabilities');
        if (!current()) return;
        if (capability['topicKind'] != true) throw const FormatException('无法确认支持主题类型。');
        checkingCapability = false;
      }
      final result = await api.createProof(
        title: title.value.text.trim(),
        sourceMarkdown: body.value.text.trim(),
        intentId: proofIntent.value,
        problemUid: proofProblem.value.text.trim().isEmpty ? null : proofProblem.value.text.trim(),
        topicKind: proofTopicKind.value,
      );
      if (!current()) return;
      if (proofTopicKind.value.isNotEmpty && result['topicKind'] != proofTopicKind.value) {
        throw const FormatException('回执未确认所选主题类型，请先在我的发表核对。');
      }
      setState(() {
        message = '主题 ${result['topicId']} ${result['state']}';
        proofWasSubmitted.value = true;
        proofResultPending.value = false;
      });
      saveAccountDraft('proof');
    } on ApiException catch (error) {
      if (current()) {
        setState(() {
          message = checkingCapability ? '无法确认支持主题类型，草稿已保留；请检查服务后重试。' : error.message;
          if (checkingCapability) {
            proofResultPending.value = recoveringUnknown;
          } else if (!checkingStatus &&
              error.status >= 400 &&
              error.status < 500 &&
              error.status != 409) {
            proofResultPending.value = false;
          }
        });
        saveAccountDraft('proof');
      }
    } on FormatException catch (error) {
      if (current()) {
        setState(() {
          message = checkingCapability ? '无法确认支持主题类型，草稿已保留；请检查服务后重试。' : error.message;
          if (checkingCapability) proofResultPending.value = recoveringUnknown;
        });
        saveAccountDraft('proof');
      }
    } catch (_) {
      if (current()) {
        setState(() {
          message = checkingCapability ? '无法确认支持主题类型，草稿已保留；请检查服务后重试。' : '提交遇到网络错误。请保持内容不变后重试。';
          if (checkingCapability) proofResultPending.value = recoveringUnknown;
        });
        if (checkingCapability) saveAccountDraft('proof');
      }
    } finally {
      if (mounted && proofOperation == operation) setState(() => publishingProof = false);
    }
  }

  void proofDraftChanged() {
    if (!proofWasSubmitted.value && !proofResultPending.value) return;
    setState(() {
      proofWasSubmitted.value = false;
      proofResultPending.value = false;
      proofIntent.value = _newProofIntent();
      message = '主题内容已更改，可以作为新的提交发送。';
    });
  }

  Future<void> logout() async {
    final api = widget.api;
    if (api == null || api.token == null) {
      setState(() => message = '请先登录。');
      return;
    }
    if (!await canLeaveAccount() || !mounted || !identical(widget.api, api) || api.token == null) return;
    final requestToken = api.token;
    try {
      await api.logout();
      if (!mounted || !identical(widget.api, api) || api.token != null) return;
      setState(() {
        if (!saveCurrentDrafts()) {
          clearPrivateData();
          message = '服务器已退出，本机草稿记录无法读取；原草稿仍保留。';
          return;
        }
        proofOperation++;
        revisionOperation++;
        publishingProof = false;
        publishingRevision = false;
        clearProofDraft();
        clearRevisionDraft();
        proofOwner.value = null;
        revisionOwner.value = null;
        proofOrigin.value = null;
        revisionOrigin.value = null;
        clearPrivateData();
        nickname.clear();
        bio.clear();
        researchAreas.clear();
        message = '已退出这一台设备，未发表草稿保留在本机供原账号恢复。';
      });
    } on ApiException catch (error) {
      if (mounted && api.token == requestToken) setState(() => message = error.message);
    }
  }

  Future<void> loadReports() async {
    final api = widget.api;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    if (api == null || token == null || owner == null) return;
    final epoch = privateOperationEpoch;
    final requestId = ++reportsRequestId;
    bool current() => reportsRequestId == requestId && currentPrivateSession(api, token, owner, epoch);
    setState(() { myReports = const []; myReportsState = 'loading'; });
    try {
      final result = await api.getMine('/api/v1/me/reports');
      final items = result['items'];
      if (items is! List || items.any((item) => item is! Map<String, dynamic> ||
          item['reportId'] is! String || !RegExp(r'^rep-[a-z0-9-]{1,80}$').hasMatch(item['reportId'] as String) ||
          item['topicId'] is! int || (item['topicId'] as int) < 1 || item['postNumber'] is! int ||
          (item['postNumber'] as int) < 1 || !['processing', 'processed', 'unknown'].contains(item['status']))) {
        throw const FormatException('举报记录格式无效');
      }
      if (!current()) return;
      setState(() {
        myReports = items.cast<Map<String, dynamic>>().map((item) => <String, dynamic>{
          'reportId': item['reportId'], 'topicId': item['topicId'],
          'postNumber': item['postNumber'], 'status': item['status'],
        }).toList();
        myReportsState = 'ready';
      });
    } catch (_) {
      if (current()) setState(() { myReports = const []; myReportsState = 'error'; });
    }
  }

  void openMyReport(Map<String, dynamic> item) {
    if (widget.api?.token == null || myReportsState != 'ready' ||
        !myReports.any((report) => identical(report, item))) {
      return;
    }
    openDiscussion(context, CommunityScope.of(context).bundle,
        item['topicId'] as int, item['postNumber'] as int, api: widget.api);
  }

  Future<void> loadSafety() async {
    final api = widget.api;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    if (api == null || token == null || owner == null) return;
    final epoch = privateOperationEpoch;
    final requestId = ++safetyRequestId;
    bool current() => safetyRequestId == requestId && currentPrivateSession(api, token, owner, epoch);
    setState(() {
      safetyFeed = const [];
      blockedUsers = const [];
      safetyFeedState = 'loading';
      blockedUsersState = 'loading';
    });
    Future<void> load(String path, {required bool feed}) async {
      try {
        final result = await api.getMine(path);
        final items = result['items'];
        if (items is! List || items.any((item) => item is! Map<String, dynamic> ||
            (feed ? item['id'] is! int || (item['id'] as int) < 1 || item['title'] is! String
                : item['handle'] is! String || !RegExp(r'^[a-z0-9-]{3,32}$').hasMatch(item['handle'] as String) || item['nickname'] is! String))) {
          throw const FormatException('个人流或屏蔽名单格式无效');
        }
        if (!current()) return;
        setState(() {
          if (feed) {
            safetyFeed = items.cast<Map<String, dynamic>>();
            safetyFeedState = 'ready';
          } else {
            blockedUsers = items.cast<Map<String, dynamic>>();
            blockedUsersState = 'ready';
          }
        });
      } catch (_) {
        if (!current()) return;
        setState(() {
          if (feed) { safetyFeed = const []; safetyFeedState = 'error'; }
          else { blockedUsers = const []; blockedUsersState = 'error'; }
        });
      }
    }
    await Future.wait([load('/api/v1/me/feed', feed: true), load('/api/v1/me/blocks', feed: false)]);
  }

  Future<void> blockHandleNow(bool enabled, [String? listedHandle]) async {
    if (changingBlock) return;
    final api = widget.api;
    final handle = listedHandle ?? blockHandle.text.trim();
    final token = api?.token;
    final owner = _accountKey(api?.user);
    if (api == null || token == null || owner == null) {
      setState(() => message = '请先登录。');
      return;
    }
    if (!RegExp(r'^[a-z0-9-]{3,32}$').hasMatch(handle) ||
        (listedHandle != null && (blockedUsersState != 'ready' || !blockedUsers.any((item) => item['handle'] == listedHandle)))) {
      setState(() => message = '请核对要操作的用户名。');
      return;
    }
    final epoch = privateOperationEpoch;
    bool current() => currentPrivateSession(api, token, owner, epoch);
    safetyRequestId++;
    setState(() {
      changingBlock = true;
      safetyFeed = const [];
      blockedUsers = const [];
      safetyFeedState = 'loading';
      blockedUsersState = 'loading';
    });
    try {
      final result = enabled
          ? await api.blockUser(handle)
          : await api.unblockUser(handle);
      if (current()) {
        setState(() => message = result['handle'] == handle && result['blocked'] == enabled
            ? enabled ? '已屏蔽 $handle。公开页仍可阅读。' : '已解除屏蔽 $handle。'
            : '操作结果未确认，请核对屏蔽名单。');
      }
    } on ApiException catch (error) {
      if (current()) setState(() => message = error.message);
    } finally {
      if (current()) {
        await loadSafety();
        if (current()) setState(() => changingBlock = false);
      }
    }
  }

  Future<void> closeAccount() async {
    final api = widget.api;
    if (api == null || api.token == null) {
      setState(() => message = '请先登录。');
      return;
    }
    final requestToken = api.token;
    final closedOwner = currentAccountKey;
    try {
      final result = await api.closeAccount(
        email: email.text.trim(),
        password: password.text,
        confirmation: confirmation.text.trim(),
        intentId: 'app-close-01',
      );
      var replyDraftCleanupFailed = false;
      if (closedOwner != null && (api.replyDraftStore != null || api.accountDraftStore != null)) {
        if (api.accountDraftStore != null) {
          try {
            await api.accountDraftStore!.clearAccount(api.origin, closedOwner);
          } catch (_) {
            replyDraftCleanupFailed = true;
          }
        }
        if (api.replyDraftStore != null &&
            !identical(api.accountDraftStore?.backing, api.replyDraftStore)) {
          try {
            await api.replyDraftStore!.clearAccount(api.origin, closedOwner);
          } catch (_) {
            replyDraftCleanupFailed = true;
          }
        }
      }
      var reportCleanupFailed = closedOwner == null;
      var unidentifiedReports = 0;
      if (closedOwner != null) {
        try {
          final reportCleanup = await api.reportStore.clearAccount(api.origin, closedOwner);
          unidentifiedReports = reportCleanup.unidentifiable;
        } catch (_) {
          reportCleanupFailed = true;
        }
      }
      if (!mounted || !identical(widget.api, api)) return;
      if (api.token != null) {
        if (replyDraftCleanupFailed || reportCleanupFailed || unidentifiedReports > 0) {
          setState(() => message = '先前账号已注销，但部分本机记录未能清除或无法确认归属。');
        }
        return;
      }
      setState(() {
        final records = readSavedDrafts();
        if (records != null) {
          records.removeWhere((entry) => entry['owner'] == closedOwner && entry['origin'] == api.origin);
          savedDrafts.value = jsonEncode(records);
        }
        proofOperation++;
        revisionOperation++;
        publishingProof = false;
        publishingRevision = false;
        clearProofDraft();
        clearRevisionDraft();
        proofOwner.value = null;
        revisionOwner.value = null;
        proofOrigin.value = null;
        revisionOrigin.value = null;
        clearPrivateData();
        nickname.clear();
        bio.clear();
        researchAreas.clear();
        message = '注销回执 ${result['closureId']}。网页、小程序和 App 的登录都已失效。'
            '${records == null ? '本机部分草稿记录无法读取，请检查或清除本机待恢复草稿。' : ''}'
            '${replyDraftCleanupFailed ? '本机草稿未能全部清除，请检查应用存储。' : ''}'
            '${reportCleanupFailed ? '本机举报记录未能全部清除，请检查应用存储。' : ''}'
            '${unidentifiedReports > 0 ? '部分旧版举报记录无法确认归属，已保留。' : ''}';
      });
    } on ApiException catch (error) {
      if (mounted && identical(widget.api, api) && api.token == requestToken) {
        setState(() => message = error.status == 0 || error.status >= 500 || error.status == 409
            ? '注销结果尚未确认，本机记录已保留。请检查账号状态后再操作。'
            : error.message);
      }
    } catch (_) {
      if (mounted && identical(widget.api, api) && api.token == requestToken) {
        setState(() => message = '注销结果尚未确认，本机记录已保留。请检查账号状态后再操作。');
      }
    }
  }

  Future<void> loadReputation() async {
    final api = widget.api;
    if (api == null || api.token == null) {
      setState(() => message = '请先登录。');
      return;
    }
    final token = api.token;
    final owner = _accountKey(api.user);
    final requestId = ++reputationRequestId;
    bool current() => mounted && reputationRequestId == requestId &&
        api.token == token && _accountKey(api.user) == owner;
    try {
      final result = await api.getMine('/api/v1/me/reputation');
      if (!current()) return;
      setState(() {
        netPoints = result['netPoints'] as int?;
        trustLevel = result['publicTrustLevel'] as String?;
        reputationEntries = ((result['entries'] as List?) ?? const [])
            .cast<Map<String, dynamic>>();
        message = '风评 ${result['netPoints']} ${result['publicTrustLevel']}';
      });
    } on ApiException catch (error) {
      if (current()) setState(() => message = error.message);
    }
  }

  Future<void> submitAppeal() async {
    if (submittingAppeal) return;
    void showAppealMessage(String value) => setState(() {
      message = value;
      appealMessage = value;
    });
    final api = widget.api;
    final token = api?.token;
    final owner = _accountKey(api?.user);
    if (api == null || token == null || owner == null) {
      showAppealMessage('请先登录。');
      return;
    }
    final epoch = privateOperationEpoch;
    bool current() => currentPrivateSession(api, token, owner, epoch);
    final submittedDecision = appealDecisionId.text.trim();
    final submittedReason = appealReason.text.trim();
    setState(() {
      submittingAppeal = true;
      if (message == appealMessage) message = '';
      appealMessage = '';
    });
    try {
      final result = await api.appeal(
        decisionId: submittedDecision,
        reason: submittedReason,
      );
      if (!current()) return;
      final appealId = result['appealId'];
      final duplicate = result['duplicate'];
      if (appealId is! String || appealId.isEmpty || duplicate is! bool ||
          (!duplicate && result['state'] != 'open')) {
        showAppealMessage('申诉结果未确认，理由已保留，请核对后再操作。');
        return;
      }
      if (duplicate) {
        showAppealMessage('已有申诉，本次理由未另行提交；请保存理由并核对已有申诉。');
        return;
      }
      await loadReputation();
      if (!current()) return;
      showAppealMessage(appealDecisionId.text.trim() == submittedDecision &&
              appealReason.text.trim() == submittedReason
          ? '申诉 $appealId 已交给另一位站务。'
          : '先前填写的申诉 $appealId 已提交，当前修改未提交。');
    } on ApiException catch (error) {
      if (current()) {
        showAppealMessage(error.status == 0 || error.status >= 500
            ? '申诉结果尚未确认，理由已保留；请先核对已有申诉。'
            : error.message);
      }
    } finally {
      if (mounted && privateOperationEpoch == epoch) setState(() => submittingAppeal = false);
    }
  }

  void clearAppealMessage() {
    if (appealMessage.isEmpty) return;
    setState(() {
      if (message == appealMessage) message = '';
      appealMessage = '';
    });
  }

  @override
  Widget build(BuildContext context) {
    final api = widget.api;
    final owner = currentAccountKey;
    if (api?.token != null && owner != null && api?.accountDraftStore != null) {
      if (canUseProofDraft && (accountProofDisk.key != accountDiskKey(api!, owner, 'proof') ||
          !identical(accountProofDisk.store, api.accountDraftStore))) {
        scheduleAccountDiskLoad('proof', api, owner);
      }
      if (canUseRevisionDraft && (accountRevisionDisk.key != accountDiskKey(api!, owner, 'revision') ||
          !identical(accountRevisionDisk.store, api.accountDraftStore))) {
        scheduleAccountDiskLoad('revision', api, owner);
      }
    }
    final proofReady = accountStorageReady('proof');
    final revisionReady = accountStorageReady('revision');
    return ListView(
      restorationId: 'account-list',
      padding: const EdgeInsets.only(bottom: 120),
      children: [
        ListTile(title: Text(message)),
        TextField(
          key: const Key('login-email'),
          controller: email,
          decoration: const InputDecoration(labelText: '邮箱'),
        ),
        TextField(
          key: const Key('login-password'),
          controller: password,
          obscureText: true,
          decoration: const InputDecoration(labelText: '密码'),
        ),
        ListTile(
          key: const Key('login-button'),
          title: const Text('登录'),
          onTap: login,
        ),
        if (api?.token != null && owner != null)
          ListTile(key: const Key('my-corrections'), title: const Text('我的楼层更正'),
            onTap: () => _pushRestorableRoute(context, {'type': 'correction'})),
        if (widget.api?.token != null && (readSavedDrafts()?.any((entry) =>
            entry['owner'] == currentAccountKey && entry['origin'] == null) ?? false))
          ListTile(
            key: const Key('restore-legacy-drafts'),
            title: const Text('恢复旧版待确认草稿'),
            onTap: restoreLegacyDrafts,
          ),
        if (readSavedDrafts() == null || (readSavedDrafts()?.isNotEmpty ?? false))
          ListTile(
            key: const Key('discard-saved-drafts'),
            title: const Text('清除本机待恢复草稿'),
            onTap: discardSavedDrafts,
          ),
        if (canUseProofDraft && !proofReady) accountDiskStatus('proof'),
        if (canUseProofDraft && (proofReady || accountProofDisk.error != null && accountHasDraft('proof'))) ...[
          if (proofResultPending.value)
            const ListTile(title: Text('上次主题提交结果未确认，重试前会先查询。')),
          TextField(
            key: const Key('proof-title'),
            controller: title.value,
            enabled: !publishingProof && !proofResultPending.value,
            readOnly: !proofReady,
            decoration: const InputDecoration(labelText: '主题标题'),
            onChanged: (_) { proofDraftChanged(); saveAccountDraft('proof'); },
          ),
          TextField(
            key: const Key('proof-body'),
            controller: body.value,
            enabled: !publishingProof && !proofResultPending.value,
            readOnly: !proofReady,
            decoration: const InputDecoration(labelText: '主题正文'),
            onChanged: (_) { proofDraftChanged(); saveAccountDraft('proof'); },
          ),
          TextField(
            key: const Key('proof-problem'),
            controller: proofProblem.value,
            enabled: !publishingProof && !proofResultPending.value,
            readOnly: !proofReady,
            decoration: const InputDecoration(labelText: '关联问题编号（可留空）'),
            onChanged: (_) { proofDraftChanged(); saveAccountDraft('proof'); },
          ),
          DropdownButton<String>(
            key: const Key('proof-kind'),
            value: proofTopicKind.value,
            items: [
              const DropdownMenuItem(value: '', child: Text('类型：暂不标注')),
              const DropdownMenuItem(value: 'discussion', child: Text('普通讨论')),
              const DropdownMenuItem(value: 'proof_attempt', child: Text('证明尝试')),
              const DropdownMenuItem(value: 'new_question', child: Text('新问题')),
              if (!{'', 'discussion', 'proof_attempt', 'new_question'}.contains(proofTopicKind.value))
                DropdownMenuItem(value: proofTopicKind.value, child: const Text('类型未识别，请重新选择')),
            ],
            onChanged: !proofReady || publishingProof || proofResultPending.value ? null : (value) {
              if (value == null || value == proofTopicKind.value) return;
              setState(() => proofTopicKind.value = value);
              proofDraftChanged();
              saveAccountDraft('proof');
            },
          ),
          _ContentPreview(controller: body.value, api: widget.api, name: 'proof'),
          ListTile(
            key: const Key('publish-proof'),
            title: Text(
              publishingProof
                  ? '提交中…'
                  : proofWasSubmitted.value
                  ? '已提交；修改后可再发'
                  : proofResultPending.value
                  ? '确认 / 重试上次提交'
                  : '发表主题',
            ),
            onTap: !proofReady || publishingProof || proofWasSubmitted.value ? null : publish,
          ),
        ] else if (!canUseProofDraft)
          ListTile(
            key: const Key('proof-draft-locked'),
            title: Text(
              proofOwner.value == null ? '登录后可编辑和发表主题。' : '重新登录后恢复该账号的主题草稿。',
            ),
          ),
        if (widget.api?.token != null) ...[
          ListTile(
            key: const Key('load-my-posts'),
            title: Text(loadingMyPosts ? '正在读取我的发布…' : '刷新我的发布'),
            onTap: loadingMyPosts ? null : () => loadMyPosts(),
          ),
          if (myTopics.isEmpty && !loadingMyPosts)
            const ListTile(
              key: Key('my-posts-empty'),
              title: Text('还没有发布主题。'),
            )
          else
            for (final topic in myTopics) ...[
              ListTile(
                key: Key('my-topic-${topic['topicId']}'),
                title: Text(topic['title'] as String? ?? '未命名主题'),
                subtitle: Text(
                  (_topicKindLabel(topic['topicKind']).isEmpty ? '' : '${_topicKindLabel(topic['topicKind'])} · ') + _myTopicStateLabel(topic) +
                      ((topic['reviewReason'] as String?) == null
                          ? ''
                          : ' · 退回理由：${topic['reviewReason']}'),
                ),
                onTap: topic['state'] == 'published' && topic['publiclyListed'] == true &&
                    topic['topicId'] is int && (topic['topicId'] as int) > 0
                    ? () => openDiscussion(context, CommunityScope.of(context).bundle,
                        topic['topicId'] as int, 1, api: widget.api)
                    : null,
              ),
              if (topic['state'] == 'needs_revision')
                ListTile(
                  key: Key('revise-topic-${topic['topicId']}'),
                  title: const Text('修订退回稿'),
                  subtitle: Text(topic['reviewReason'] as String? ?? ''),
                  onTap: () => openRevision(topic),
                ),
            ],
          if (myReplies.isEmpty && !loadingMyPosts)
            const ListTile(
              key: Key('my-replies-empty'),
              title: Text('还没有回复。'),
            )
          else
            for (final reply in myReplies)
              ListTile(
                key: Key('my-reply-${reply['topicId']}-${reply['postNumber']}'),
                title: Text(
                  '${reply['topicTitle']} · 第 ${reply['postNumber']} 楼',
                ),
                subtitle: Text(
                  '${_submissionStateLabel(reply['state'])} · ${_replyPreview(reply)}',
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                onTap: () {
                  final topicId = reply['topicId'] as int?;
                  final postNumber = reply['postNumber'] as int?;
                  if (topicId == null || postNumber == null) {
                    setState(() => message = '这条回复暂时无法定位，请刷新本人发布列表。');
                    return;
                  }
                  openDiscussion(
                    context,
                    CommunityScope.of(context).bundle,
                    topicId,
                    postNumber,
                    api: widget.api,
                  );
                },
              ),
        ],
        if (canUseRevisionDraft && !revisionReady) accountDiskStatus('revision'),
        if (canUseRevisionDraft && revisionTopicId.value >= 0 &&
            (revisionReady || accountRevisionDisk.error != null)) ...[
          if (revisionResultPending.value)
            const ListTile(
              key: Key('revision-pending'),
              title: Text('修订结果未确认。重试前会先查询。'),
            ),
          TextField(
            key: const Key('revision-body'),
            controller: revisionBody.value,
            enabled: !publishingRevision &&
                !revisionResultPending.value &&
                !revisionWasSubmitted.value,
            readOnly: !revisionReady,
            decoration: const InputDecoration(labelText: '退回稿修订正文'),
            onChanged: (_) => saveAccountDraft('revision'),
          ),
          _ContentPreview(controller: revisionBody.value, api: widget.api, name: 'revision'),
          ListTile(
            key: const Key('submit-revision'),
            title: Text(
              publishingRevision
                  ? '提交修订中…'
                  : revisionWasSubmitted.value
                  ? '已重交，等待审核'
                  : revisionResultPending.value
                  ? '确认 / 重试修订'
                  : '重新提交修订稿',
            ),
            onTap: !revisionReady || publishingRevision || revisionWasSubmitted.value
                ? null
                : submitRevision,
          ),
          if (revisionResultPending.value)
            ListTile(
              key: const Key('recover-revision-edit'),
              title: const Text('已核对，继续编辑'),
              onTap: revisionReady && !publishingRevision ? recoverRevisionEdit : null,
            ),
          if (!revisionResultPending.value && !publishingRevision && !revisionWasSubmitted.value)
            ListTile(
              key: const Key('discard-revision'),
              title: const Text('放弃当前修订草稿'),
              onTap: revisionReady ? discardRevisionDraft : null,
            ),
        ],
        if (api?.token != null && owner != null && !api!.accountClosedLocally(owner) && _validPublicHandle(api.user?['handle']))
          ListTile(
            key: const Key('my-public-profile'),
            title: const Text('查看我的公开资料'),
            onTap: () => _openPublicProfile(context, api.user!['handle'] as String),
          ),
        TextField(
          key: const Key('profile-nickname'),
          controller: nickname,
          decoration: const InputDecoration(labelText: '昵称'),
        ),
        TextField(
          key: const Key('profile-bio'),
          controller: bio,
          decoration: const InputDecoration(labelText: '简介'),
        ),
        TextField(
          key: const Key('profile-areas'),
          controller: researchAreas,
          decoration: const InputDecoration(labelText: '研究方向'),
        ),
        SwitchListTile(
          key: const Key('profile-badge'),
          title: const Text('公开显示校内标识'),
          value: campusBadgeVisible,
          onChanged: (value) => setState(() => campusBadgeVisible = value),
        ),
        ListTile(
          key: const Key('save-profile'),
          title: const Text('保存公开资料'),
          onTap: savingProfile ? null : saveProfile,
        ),
        ListTile(
          key: const Key('load-notifications'),
          title: const Text('站内通知'),
          onTap: loadNotifications,
        ),
        for (final item in notifications)
          ListTile(
            key: Key('notice-${item['id']}'),
            title: Text(item['body'] as String),
            subtitle: Text(
              '${item['read'] == true ? '已读' : '未读'}'
              '${item['topicId'] is int && item['postNumber'] is int ? ' · ${item['topicId']}/${item['postNumber']}' : ''}',
            ),
            onTap: openingNotification ? null : () => openNotification(item),
          ),
        ListTile(
          key: const Key('load-reputation'),
          title: const Text('本人风评'),
          onTap: loadReputation,
        ),
        if (netPoints != null)
          ListTile(
            key: const Key('reputation-summary'),
            title: Text('净分 $netPoints · $trustLevel'),
            subtitle: const Text('扣分理由只给本人看。申诉由另一位站务处理。'),
          ),
        for (final entry in reputationEntries)
          ListTile(
            key: Key('reputation-${entry['decisionId']}'),
            title: Text('${entry['pointsDelta']} · ${entry['reason']}'),
            subtitle: Text(
              '申诉 ${_appealStateLabel(entry['appealState'])} · ${entry['topicId']}/${entry['postNumber']}'
              '${entry['appealState'] == 'adjusted' && entry['effectivePointsDelta'] is int ? '\n复核后本条分值：${entry['effectivePointsDelta']}' : ''}'
              '${entry['restrictionKind'] == 'posting' && entry['restrictionActive'] is bool ? '\n${entry['restrictionEnforced'] == false ? '历史记录，未执行发表限制' : '${entry['restrictionActive'] == true ? '发表限制生效中' : '本条发表限制已结束'}${entry['expiresAt'] is String && (entry['expiresAt'] as String).isNotEmpty ? '；截止时间：${entry['expiresAt']}' : '；无预设截止时间'}'}' : ''}'
              '${entry['reviewReason'] is String && (entry['reviewReason'] as String).isNotEmpty ? '\n复核理由：${entry['reviewReason']}' : ''}',
            ),
            onTap: () {
              appealDecisionId.text = entry['decisionId'] as String? ?? '';
              setState(() { appealMessage = ''; message = '已选决定 ${entry['decisionId']}'; });
            },
          ),
        TextField(
          key: const Key('appeal-decision-id'),
          controller: appealDecisionId,
          onChanged: (_) => clearAppealMessage(),
          decoration: const InputDecoration(labelText: '决定编号'),
        ),
        TextField(
          key: const Key('appeal-reason'),
          controller: appealReason,
          onChanged: (_) => clearAppealMessage(),
          decoration: const InputDecoration(labelText: '申诉理由'),
        ),
        if (appealMessage.isNotEmpty)
          ListTile(key: const Key('appeal-feedback'), title: Text(appealMessage)),
        ListTile(
          key: const Key('submit-appeal'),
          title: const Text('提交申诉'),
          onTap: submittingAppeal ? null : submitAppeal,
        ),
        if (widget.api?.token != null) ...[
          ListTile(key: const Key('load-my-reports'), title: const Text('查看我的举报'),
            subtitle: const Text('受理不代表举报成立，也不会自动改变风评。'), onTap: loadReports),
          if (myReportsState == 'loading') const ListTile(title: Text('正在读取举报记录…')),
          if (myReportsState == 'error') const ListTile(title: Text('举报记录读取失败，请重试。')),
          if (myReportsState == 'ready' && myReports.isEmpty) const ListTile(title: Text('还没有举报记录。')),
          if (myReportsState == 'ready')
            for (final item in myReports)
              ListTile(key: Key('my-report-${item['reportId']}'),
                title: Text('举报 ${item['reportId']} · ${item['status'] == 'processing' ? '处理中' : item['status'] == 'processed' ? '已处理' : '状态待核对'}'),
                subtitle: Text('讨论 ${item['topicId']} · 第 ${item['postNumber']} 楼'),
                onTap: () => openMyReport(item)),
          ListTile(
            key: const Key('refresh-safety'),
            title: const Text('查看个人流与屏蔽名单'),
            subtitle: const Text('屏蔽只影响个人流，公开讨论仍可阅读。'),
            onTap: changingBlock ? null : loadSafety,
          ),
          if (safetyFeedState == 'loading') const ListTile(title: Text('正在读取个人流…')),
          if (safetyFeedState == 'error') const ListTile(title: Text('个人流读取失败，请重试。')),
          if (safetyFeedState == 'ready' && safetyFeed.isEmpty) const ListTile(title: Text('个人流暂无主题。')),
          if (safetyFeedState == 'ready')
            for (final item in safetyFeed)
              ListTile(key: Key('safety-feed-${item['id']}'), title: Text(item['title'] as String),
                onTap: () => openDiscussion(context, CommunityScope.of(context).bundle, item['id'] as int, 1, api: widget.api)),
          if (blockedUsersState == 'loading') const ListTile(title: Text('正在读取屏蔽名单…')),
          if (blockedUsersState == 'error') const ListTile(title: Text('屏蔽名单读取失败，请重试。')),
          if (blockedUsersState == 'ready' && blockedUsers.isEmpty) const ListTile(title: Text('还没有屏蔽用户。')),
          if (blockedUsersState == 'ready')
            for (final item in blockedUsers)
              ListTile(key: Key('unblock-listed-${item['handle']}'),
                title: Text('${item['nickname']} · ${item['handle']}'), subtitle: const Text('点击解除屏蔽'),
                onTap: changingBlock ? null : () => blockHandleNow(false, item['handle'] as String)),
        ],
        TextField(
          key: const Key('block-handle'),
          controller: blockHandle,
          decoration: const InputDecoration(labelText: '屏蔽用户名'),
        ),
        ListTile(
          key: const Key('block-user'),
          title: const Text('屏蔽这位用户'),
          onTap: changingBlock ? null : () => blockHandleNow(true),
        ),
        ListTile(
          key: const Key('unblock-user'),
          title: const Text('解除屏蔽'),
          onTap: changingBlock ? null : () => blockHandleNow(false),
        ),
        const ListTile(
          title: Text('支持联系 support@campus.example。演示环境不会向外发送邮件。'),
        ),
        ListTile(
          key: const Key('logout-device'),
          title: const Text('退出这一台设备'),
          onTap: logout,
        ),
        const ListTile(
          title: Text(
            '注销会让网页、小程序和 App 一起退出。已公开的帖子和楼层仍保留。这不是只退出这一台设备，也不是只解除微信绑定。',
          ),
        ),
        TextField(
          key: const Key('closure-confirmation'),
          controller: confirmation,
          decoration: const InputDecoration(labelText: '确认语'),
        ),
        ListTile(
          key: const Key('close-account'),
          title: const Text('注销社区账号'),
          onTap: closeAccount,
        ),
      ],
    );
  }
}

class SearchPage extends StatefulWidget {
  const SearchPage({super.key, required this.bundle, this.api});

  final DemoBundle bundle;
  final CommunityApi? api;

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> with RestorationMixin, RouteAware, WidgetsBindingObserver, _PublicReadLifecycle<SearchPage> {
  final query = RestorableTextEditingController();
  final scope = RestorableString('all');
  final savedPosition = RestorableStringN(null);
  final searchListKey = GlobalKey();
  final searchScroll = ScrollController();
  final resultKeys = <String, GlobalKey>{};
  List<Map<String, dynamic>> items = const [];
  String message = '请输入要查找的内容。';
  bool loading = false;
  bool hasSearched = false;
  String? nextCursor;
  int pagesLoaded = 0;
  bool userScrolling = false;
  bool showBackToTop = false;
  ({String key, String query, String scope, String? origin, int pages, double offset})? returnPosition;

  @override
  void initState() {
    super.initState();
    searchScroll.addListener(updateBackToTop);
  }

  void updateBackToTop() {
    final show = searchScroll.hasClients && searchScroll.offset > 240;
    if (mounted && show != showBackToTop) setState(() { showBackToTop = show; });
  }

  void backToTop() {
    if (!searchScroll.hasClients) return;
    userScrolling = false;
    returnPosition = null;
    savedPosition.value = null;
    searchScroll.jumpTo(0);
  }

  @override
  String get restorationId => 'search-page';

  @override
  void didUpdateWidget(covariant SearchPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.api != widget.api) {
      _readEpoch++;
      returnPosition = null;
      savedPosition.value = null;
      resultKeys.clear();
      if (hasSearched) {
        runQuery();
      } else {
        items = const [];
        nextCursor = null;
        loading = false;
      }
    }
  }

  @override
  void restoreState(RestorationBucket? oldBucket, bool initialRestore) {
    registerForRestoration(scope, 'scope');
    registerForRestoration(query, 'query');
    registerForRestoration(savedPosition, 'position');
    try {
      final value = jsonDecode(savedPosition.value ?? 'null');
      if (value is Map && value['key'] is String && value['query'] is String && value['scope'] is String &&
          (value['origin'] == null || value['origin'] is String) && value['pages'] is int &&
          value['pages'] > 0 && value['pages'] <= 1000 && value['offset'] is num &&
          (value['offset'] as num).isFinite && value['offset'] >= 0) {
        returnPosition = (key: value['key'] as String, query: value['query'] as String, scope: value['scope'] as String,
          origin: value['origin'] as String?, pages: value['pages'] as int, offset: (value['offset'] as num).toDouble());
      } else { savedPosition.value = null; }
    } catch (_) { savedPosition.value = null; }
    if (query.value.text.isNotEmpty) {
      hasSearched = true;
      final epoch = _readEpoch;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && epoch == _readEpoch && _readRoute?.isCurrent == true) runQuery(restorePosition: true);
      });
    }
  }

  @override
  void dispose() {
    query.dispose();
    scope.dispose();
    savedPosition.dispose();
    searchScroll.dispose();
    super.dispose();
  }

  String resultKey(Map<String, dynamic> item) => jsonEncode([item['kind'], item['id']?.toString()]);

  GlobalKey keyForResult(Map<String, dynamic> item) =>
      resultKeys.putIfAbsent(resultKey(item), () => GlobalKey());

  void rememberPosition(Map<String, dynamic> selected, {bool onlySave = false}) {
    final viewport = searchListKey.currentContext?.findRenderObject();
    var first = selected;
    if (viewport is RenderBox && viewport.hasSize) {
      final bounds = viewport.localToGlobal(Offset.zero) & viewport.size;
      for (final item in items) {
        final box = resultKeys[resultKey(item)]?.currentContext?.findRenderObject();
        if (box is RenderBox && box.hasSize && (box.localToGlobal(Offset.zero) & box.size).overlaps(bounds)) {
          first = item;
          break;
        }
      }
    }
    final api = widget.api ?? CommunityScope.of(context).api;
    final position = (key: resultKey(first), query: query.value.text.trim(), scope: scope.value,
      origin: api?.origin, pages: pagesLoaded < 1 ? 1 : pagesLoaded,
      offset: searchScroll.hasClients ? searchScroll.offset : 0.0);
    if (!onlySave) returnPosition = position;
    savedPosition.value = jsonEncode({'key': position.key, 'query': position.query, 'scope': position.scope,
      'origin': position.origin, 'pages': position.pages, 'offset': position.offset});
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if ((state == AppLifecycleState.hidden || state == AppLifecycleState.paused) &&
        _readRoute?.isCurrent == true && returnPosition == null && hasSearched && items.isNotEmpty) {
      rememberPosition(items.first);
    }
    super.didChangeAppLifecycleState(state);
  }

  void restoreResult(String key, double offset, int epoch, {int attempt = 0}) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || epoch != _readEpoch || _readRoute?.isCurrent != true || !searchScroll.hasClients) return;
      if (attempt == 0) {
        searchScroll.jumpTo(offset.clamp(0.0, searchScroll.position.maxScrollExtent));
        restoreResult(key, offset, epoch, attempt: 1);
        return;
      }
      final target = resultKeys[key]?.currentContext;
      if (target != null) {
        Scrollable.ensureVisible(target, alignment: 0, duration: Duration.zero);
        return;
      }
      final index = items.indexWhere((item) => resultKey(item) == key);
      if (index < 0 || items.isEmpty) return;
      if (attempt >= 12) {
        setState(() { message = '已重新读取结果，暂时无法定位上次阅读位置。'; });
        return;
      }
      final max = searchScroll.position.maxScrollExtent;
      var estimate = max * index / items.length;
      if (attempt > 1) {
        final viewport = searchListKey.currentContext?.findRenderObject();
        if (viewport is RenderBox && viewport.hasSize) {
          final bounds = viewport.localToGlobal(Offset.zero) & viewport.size;
          final visible = <int>[];
          for (var i = 0; i < items.length; i++) {
            final box = resultKeys[resultKey(items[i])]?.currentContext?.findRenderObject();
            if (box is RenderBox && box.hasSize && (box.localToGlobal(Offset.zero) & box.size).overlaps(bounds)) visible.add(i);
          }
          if (visible.isNotEmpty && (index < visible.first || index > visible.last)) {
            final distance = index < visible.first ? visible.first - index : index - visible.last;
            var step = distance * (max + bounds.height) / items.length;
            if (step < bounds.height / 2) step = bounds.height / 2;
            estimate = searchScroll.offset + (index < visible.first ? -step : step);
          }
        }
      }
      searchScroll.jumpTo(estimate.clamp(0.0, max));
      restoreResult(key, offset, epoch, attempt: attempt + 1);
    });
    WidgetsBinding.instance.scheduleFrame();
  }

  String searchPath(String value, String selected, [String? cursor]) {
    final params = <String>['q=${Uri.encodeQueryComponent(value)}'];
    if (selected != 'all') params.add('scope=${Uri.encodeQueryComponent(selected)}');
    if (cursor != null) params.add('cursor=${Uri.encodeQueryComponent(cursor)}');
    return '/api/v1/search?${params.join('&')}';
  }

  List<Map<String, dynamic>> checkedHits(Map<String, dynamic> body, String value, String selected) {
    if ((body['query'] != null && body['query'] != value) ||
        (body['scope'] == null ? selected != 'all' : body['scope'] != selected) ||
        body['items'] is! List) {
      throw const FormatException('invalid search response');
    }
    final found = (body['items'] as List).cast<Map<String, dynamic>>();
    if (selected != 'all' && found.any((item) => item['kind'] != selected)) {
      throw const FormatException('invalid search scope');
    }
    return found;
  }

  void selectScope(String selected) {
    if (!['all', 'problem', 'news', 'discussion'].contains(selected) || scope.value == selected) return;
    _readEpoch++;
    returnPosition = null;
    savedPosition.value = null;
    resultKeys.clear();
    setState(() {
      scope.value = selected;
      items = const [];
      nextCursor = null;
      loading = false;
    });
    if (hasSearched) runQuery();
  }

  @override
  Future<void> reload() async {
    if (hasSearched) await runQuery(restorePosition: true);
  }

  void editQuery(String value) {
    _readEpoch++;
    returnPosition = null;
    savedPosition.value = null;
    resultKeys.clear();
    setState(() {
      items = const [];
      nextCursor = null;
      loading = false;
      hasSearched = false;
      message = value.trim().isEmpty ? '请输入要查找的内容。' : '输入已变化，请重新搜索。';
    });
  }

  Future<void> runQuery({bool restorePosition = false}) async {
    final value = query.value.text.trim();
    final selected = scope.value;
    final epoch = ++_readEpoch;
    var position = restorePosition ? returnPosition : null;
    if (!restorePosition) { returnPosition = null; savedPosition.value = null; }
    if (value.isEmpty) {
      returnPosition = null;
      setState(() {
        items = const [];
        nextCursor = null;
        loading = false;
        hasSearched = false;
        message = '请输入要查找的内容。';
      });
      return;
    }
    hasSearched = true;
    final api = widget.api ?? CommunityScope.of(context).api;
    if (position != null && (position.query != value || position.scope != selected || position.origin != api?.origin)) {
      position = null;
      returnPosition = null;
      savedPosition.value = null;
    }
    if (api == null) {
      returnPosition = null;
      final found = widget.bundle.search(value).where((item) => selected == 'all' || item['kind'] == selected).toList();
      pagesLoaded = 1;
      setState(() {
        items = found;
        nextCursor = null;
        loading = false;
        message = position != null && !found.any((item) => resultKey(item) == position!.key)
            ? '上次阅读位置已变化，已显示最新结果。' : found.isEmpty ? '没有找到公开内容。' : '';
      });
      if (position != null && found.any((item) => resultKey(item) == position!.key)) {
        restoreResult(position.key, position.offset, epoch);
      }
      return;
    }
    setState(() {
      loading = true;
      items = const [];
      nextCursor = null;
      message = '';
    });
    try {
      final body = await api.getPublic(searchPath(value, selected));
      if (!mounted || epoch != _readEpoch) return;
      final seen = <String>{};
      final found = checkedHits(body, value, selected).where((item) => seen.add(resultKey(item))).toList();
      var cursor = body['nextCursor'] as String?;
      var pages = 1;
      String? recoveryError;
      while (position != null && !found.any((item) => resultKey(item) == position!.key) && cursor != null && pages < position.pages) {
        try {
          final next = await api.getPublic(searchPath(value, selected, cursor));
          if (!mounted || epoch != _readEpoch) return;
          final incoming = checkedHits(next, value, selected);
          found.addAll(incoming.where((item) => seen.add(resultKey(item))));
          pages++;
          final nextValue = next['nextCursor'] as String?;
          if (nextValue == cursor) { cursor = null; recoveryError = '分页状态已变化，请重新搜索。'; break; }
          cursor = nextValue;
        } on ApiException catch (error) {
          if (!mounted || epoch != _readEpoch) return;
          if (error.status == 409 && error.code == 'snapshot_expired') {
            cursor = null;
            recoveryError = '搜索结果已变化，请重新搜索。';
          } else {
            recoveryError = '暂时无法恢复上次阅读位置，请继续加载或重新搜索。';
          }
          break;
        } catch (_) {
          if (!mounted || epoch != _readEpoch) return;
          recoveryError = '暂时无法恢复上次阅读位置，请继续加载或重新搜索。';
          break;
        }
      }
      if (!mounted || epoch != _readEpoch) return;
      pagesLoaded = pages;
      final foundPosition = position != null && found.any((item) => resultKey(item) == position!.key);
      if (position != null && !foundPosition && recoveryError == null) savedPosition.value = null;
      returnPosition = null;
      setState(() {
        items = found;
        nextCursor = cursor;
        loading = false;
        message = recoveryError ?? (position != null && !foundPosition
            ? '上次阅读位置已变化，已显示最新结果。' : found.isEmpty
            ? (nextCursor == null ? '没有找到公开内容。' : '本页没有公开结果，可继续加载。')
            : '与网站搜索一致。');
      });
      if (foundPosition) restoreResult(position.key, position.offset, epoch);
    } on ApiException catch (error) {
      if (!mounted || epoch != _readEpoch) return;
      returnPosition = null;
      setState(() {
        loading = false;
        items = const [];
        message = error.message;
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch) return;
      returnPosition = null;
      setState(() {
        loading = false;
        items = const [];
        message = '搜索暂时不能使用，请重试。';
      });
    }
  }

  Future<void> loadMore() async {
    final cursor = nextCursor;
    final api = widget.api ?? CommunityScope.of(context).api;
    final value = query.value.text.trim();
    final selected = scope.value;
    if (cursor == null || api == null || loading || !hasSearched || value.isEmpty) return;
    final epoch = ++_readEpoch;
    setState(() { loading = true; message = ''; });
    try {
      final body = await api.getPublic(searchPath(value, selected, cursor));
      final incoming = checkedHits(body, value, selected);
      final next = body['nextCursor'] as String?;
      if (!mounted || epoch != _readEpoch) return;
      pagesLoaded++;
      setState(() {
        final seen = items.map(resultKey).toSet();
        items = [...items, ...incoming.where((item) => seen.add(resultKey(item)))];
        nextCursor = next == cursor ? null : next;
        message = next == cursor ? '分页状态已变化，请重新搜索。'
            : items.isEmpty ? (next == null ? '没有找到公开内容。' : '本页没有公开结果，可继续加载。') : '';
        loading = false;
      });
    } on ApiException catch (error) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() {
        loading = false;
        if (error.status == 409 && error.code == 'snapshot_expired') {
          nextCursor = null;
          message = '搜索结果已变化，请重新搜索。';
        } else {
          message = error.message;
        }
      });
    } catch (_) {
      if (!mounted || epoch != _readEpoch) return;
      setState(() { loading = false; message = '加载失败，请重试。'; });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('搜索')),
      floatingActionButton: showBackToTop && !loading
          ? FloatingActionButton.small(key: const Key('search-back-to-top'), tooltip: '回到顶部',
              onPressed: backToTop, child: const Icon(Icons.arrow_upward))
          : null,
      body: NotificationListener<ScrollNotification>(
      onNotification: (notification) {
        if (notification.depth != 0) return false;
        if (notification is ScrollStartNotification && notification.dragDetails != null) {
          userScrolling = true;
        } else if (notification is ScrollEndNotification) {
          if (userScrolling) {
            final epoch = _readEpoch;
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted && epoch == _readEpoch && _readRoute?.isCurrent == true &&
                  hasSearched && items.isNotEmpty && !loading) {
                rememberPosition(items.first, onlySave: true);
              }
            });
            WidgetsBinding.instance.scheduleFrame();
          }
          userScrolling = false;
        }
        return false;
      },
      child: ListView(
        key: searchListKey,
        controller: searchScroll,
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: TextField(
              key: const Key('search-box'),
              controller: query.value,
              onChanged: editQuery,
              onSubmitted: (_) => runQuery(),
              textInputAction: TextInputAction.search,
              restorationId: 'search-query',
              decoration: const InputDecoration(labelText: '搜索'),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Wrap(spacing: 8, children: [
              for (final entry in const {'all': '全部', 'problem': '问题', 'news': '新闻', 'discussion': '讨论'}.entries)
                ChoiceChip(key: Key('search-scope-${entry.key}'), label: Text(entry.value),
                  selected: scope.value == entry.key, onSelected: (_) => selectScope(entry.key)),
            ]),
          ),
          ListTile(
            key: const Key('run-search'),
            title: Text(loading ? '搜索中…' : '搜索'),
            onTap: loading ? null : runQuery,
          ),
          if (message.isNotEmpty)
            ListTile(key: const Key('search-message'), title: Text(message)),
          for (final item in items)
            KeyedSubtree(
              key: keyForResult(item),
              child: ListTile(
              key: Key('hit-${item['id']}'),
              title: Text(item['title'] as String),
              onTap: () {
                if (item['kind'] == 'problem') {
                  rememberPosition(item);
                  openProblem(
                    context,
                    widget.bundle,
                    uid: item['id'] as String,
                    api: widget.api,
                  );
                } else if (item['kind'] == 'discussion') {
                  final id = int.tryParse(item['id']?.toString() ?? '');
                  if (id != null && id > 0 && id <= 9007199254740991) {
                    rememberPosition(item);
                    openDiscussion(context, widget.bundle, id, 1, api: widget.api);
                  }
                } else if (item['kind'] == 'news') {
                  var slug = item['slug'] as String?;
                  if (slug == null || slug.isEmpty) {
                    final uri = Uri.tryParse(item['publicUrl'] as String? ?? '');
                    if (uri != null && uri.pathSegments.length == 2 && uri.pathSegments.first == 'news') {
                      slug = uri.pathSegments.last;
                    }
                  }
                  if (slug != null && slug.isNotEmpty && slug != '.' && slug != '..' && !RegExp(r'[/?#]').hasMatch(slug)) {
                    rememberPosition(item);
                    _pushRestorableRoute(context, {'type': 'news', 'slug': slug});
                  }
                }
              },
            )),
          if (nextCursor != null)
            ListTile(key: const Key('load-more-search'),
              title: Text(loading ? '正在加载…' : '加载更多'), onTap: loading ? null : loadMore),
        ],
      )),
    );
  }
}

Future<void> _reportFloor(
  BuildContext context,
  int topicId,
  int postNumber,
) async {
  final api = CommunityScope.of(context).api;
  if (api == null || api.token == null || _accountKey(api.user) == null) {
    ScaffoldMessenger.of(context)
        .showSnackBar(const SnackBar(content: Text('请先登录。')));
    return;
  }
  await showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (_) => _ReportDialog(api: api, topicId: topicId, postNumber: postNumber),
  );
}

class _ReportDialog extends StatefulWidget {
  const _ReportDialog({required this.api, required this.topicId, required this.postNumber});

  final CommunityApi api;
  final int topicId;
  final int postNumber;

  @override
  State<_ReportDialog> createState() => _ReportDialogState();
}

class _ReportDialogState extends State<_ReportDialog> {
  final note = TextEditingController();
  String intent = _newReportIntent();
  late final String? owner = _accountKey(widget.api.user);
  late final String? token = widget.api.token;
  String? rule;
  String message = '';
  bool loading = true;
  bool storageError = false;
  bool corruptRecord = false;
  String? recordFingerprint;
  bool sending = false;
  bool pending = false;
  bool submitted = false;
  Future<String?>? unsentRevision;
  int unsentWrites = 0;
  Object? unsentError;
  bool allowClose = false;
  String? lockedUnsentNote;

  bool get sameSession => widget.api.token == token && _accountKey(widget.api.user) == owner &&
      !widget.api.accountClosedLocally(owner);

  void lockChangedSession() {
    setState(() {
      if (!pending && !submitted && note.text.isNotEmpty) lockedUnsentNote = note.text;
      note.clear();
      rule = null;
      pending = false;
      corruptRecord = false;
      recordFingerprint = null;
      storageError = true;
      message = '登录状态已变化，请使用原账号重新打开举报。';
    });
  }

  @override
  void initState() {
    super.initState();
    widget.api.sessionInvalidations.addListener(onSessionInvalidated);
    loadPending();
  }

  void onSessionInvalidated() {
    if (mounted && !sameSession) lockChangedSession();
  }

  Future<void> loadPending() async {
    try {
      final fingerprint = await widget.api.reportStore.fingerprint(widget.api.origin, owner!, widget.topicId, widget.postNumber);
      recordFingerprint = fingerprint;
      final body = await widget.api.reportStore.load(widget.api.origin, owner!, widget.topicId, widget.postNumber);
      final draft = await widget.api.reportStore.loadUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber);
      if (!mounted) return;
      if (!sameSession) {
        loading = false;
        lockChangedSession();
        return;
      }
      setState(() {
        loading = false;
        storageError = false;
        corruptRecord = false;
        pending = false;
        unsentRevision = Future.value(draft.revision);
        unsentError = null;
        note.clear();
        rule = null;
        if (body != null) {
          intent = body['intentId'] as String;
          rule = body['ruleCode'] as String;
          note.text = body['note'] as String;
          pending = true;
          message = '上次举报结果未确认，重试前会先查询。';
        } else if (draft.data != null) {
          intent = draft.data!['intentId'] as String;
          rule = draft.data!['ruleCode'] as String?;
          note.text = draft.data!['note'] as String;
          message = '已恢复尚未提交的举报草稿。';
        }
      });
    } on FormatException {
      if (mounted && sameSession) {
        setState(() { loading = false; storageError = true; corruptRecord = true; message = '本机举报记录已损坏，无法确认上次结果。'; });
      } else if (mounted) {
        loading = false;
        lockChangedSession();
      }
    } catch (_) {
      if (mounted) setState(() { loading = false; storageError = true; message = '无法读取本机举报记录，请稍后重试。'; });
    }
  }

  Future<void> saveUnsentDraft() async {
    final previous = unsentRevision;
    if (previous == null || loading || storageError || pending || submitted || sending || !sameSession) return;
    final next = widget.api.reportStore.saveUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber,
        rule: rule, note: note.text, intentId: intent, expected: previous);
    unsentRevision = next;
    setState(() => unsentWrites++);
    try {
      await next;
    } catch (error) {
      if (mounted) setState(() { unsentError = error; message = '举报草稿未能保存，请先复制内容再关闭。'; });
    } finally {
      if (mounted) setState(() => unsentWrites--);
    }
  }

  Future<void> retireMatchingUnsent() async {
    final draft = await widget.api.reportStore.loadUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber);
    final data = draft.data;
    if (data == null || data['intentId'] != intent || data['ruleCode'] != rule ||
        (data['note'] as String).trim() != note.text.trim()) {
      return;
    }
    final removed = await widget.api.reportStore.discardUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber,
        expected: Future.value(draft.revision));
    if (!removed) throw StateError('举报草稿已变化');
  }

  Future<void> restoreRejectedUnsent() async {
    final draft = await widget.api.reportStore.loadUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber);
    final existing = draft.data;
    if (existing != null && (existing['intentId'] != intent || existing['ruleCode'] != rule || existing['note'] != note.text)) {
      throw StateError('另有举报草稿');
    }
    unsentRevision = existing == null
        ? widget.api.reportStore.saveUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber,
            rule: rule, note: note.text, intentId: intent, expected: Future.value(draft.revision))
        : Future.value(draft.revision);
    await unsentRevision;
  }

  Future<void> discardUnsentDraft() async {
    if (loading || sending || pending || submitted || unsentWrites > 0 || unsentError != null || !sameSession) return;
    final revision = unsentRevision;
    if (revision == null) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('清除未提交的举报草稿？'),
        content: const Text('清除后将无法恢复这份本机草稿。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('继续编辑')),
          TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('确认清除')),
        ],
      ),
    );
    if (!mounted || confirmed != true || !sameSession || !identical(unsentRevision, revision)) return;
    setState(() => sending = true);
    try {
      final removed = await widget.api.reportStore.discardUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber,
          expected: revision);
      if (!mounted || !sameSession) return;
      if (!removed) {
        setState(() => message = '本机草稿已变化，请重新打开后检查。');
        return;
      }
      final latest = await widget.api.reportStore.loadUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber);
      if (!mounted || !sameSession) return;
      if (latest.data != null) {
        setState(() => message = '本机草稿已变化，请重新打开后检查。');
        return;
      }
      setState(() {
        unsentRevision = Future.value(latest.revision);
        note.clear();
        rule = null;
        intent = _newReportIntent();
        message = '未提交的举报草稿已清除。';
      });
    } catch (_) {
      if (mounted && sameSession) setState(() => message = '草稿未能清除，请检查本机存储后重试。');
    } finally {
      if (mounted) setState(() => sending = false);
    }
  }

  Future<void> closeReport() async {
    if (sending || unsentWrites > 0) return;
    if (unsentError != null) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('举报草稿未保存'),
          content: const Text('关闭后未保存的说明可能丢失。请先复制内容或选择继续编辑。'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('继续编辑')),
            TextButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('仍要关闭')),
          ],
        ),
      );
      if (!mounted || confirmed != true) return;
    }
    setState(() => allowClose = true);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) Navigator.of(context).maybePop();
    });
  }

  Future<void> discardReport() async {
    if (sending || loading || recordFingerprint == null || (!pending && !corruptRecord)) return;
    if (!sameSession) { lockChangedSession(); return; }
    final expected = recordFingerprint!;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('清除本机举报记录？'),
        content: const Text('这不会撤回可能已受理的举报。清除后无法继续确认原结果，再次提交可能产生重复举报。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('取消')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('清除记录')),
        ],
      ),
    );
    if (!mounted || confirmed != true) return;
    if (!sameSession) { lockChangedSession(); return; }
    setState(() => sending = true);
    try {
      final removed = await widget.api.reportStore.discardIfFingerprint(
          widget.api.origin, owner!, widget.topicId, widget.postNumber, expected);
      if (!mounted) return;
      if (!sameSession) { lockChangedSession(); return; }
      if (!removed) {
        setState(() => loading = true);
        await loadPending();
        if (mounted && sameSession) setState(() => message = '记录已变化，请重新确认。');
        return;
      }
      late final ReplyDraftSnapshot draft;
      try {
        draft = await widget.api.reportStore.loadUnsent(widget.api.origin, owner!, widget.topicId, widget.postNumber);
      } catch (_) {
        if (mounted && sameSession) {
          setState(() { pending = false; storageError = true; message = '待确认记录已清除，但本机草稿无法读取。'; });
        }
        return;
      }
      if (!mounted || !sameSession) return;
      setState(() {
        pending = false;
        corruptRecord = false;
        storageError = false;
        recordFingerprint = null;
        unsentRevision = Future.value(draft.revision);
        rule = draft.data?['ruleCode'] as String?;
        note.text = draft.data?['note'] as String? ?? '';
        intent = draft.data?['intentId'] as String? ?? _newReportIntent();
        message = draft.data == null ? '本机记录已清除。请确认原举报情况后再提交。' : '待确认记录已清除，并恢复了另一份未提交草稿。';
      });
    } catch (_) {
      if (mounted && sameSession) setState(() => message = '本机记录未能清除，请检查存储后重试。');
    } finally {
      if (mounted) setState(() => sending = false);
    }
  }

  @override
  void dispose() {
    widget.api.sessionInvalidations.removeListener(onSessionInvalidated);
    note.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    if (loading || storageError || sending || submitted) return;
    if (!sameSession) {
      lockChangedSession();
      return;
    }
    if (rule == null || note.text.trim().isEmpty) {
      setState(() => message = '请选择举报原因并填写说明。');
      return;
    }
    final recovering = pending;
    setState(() {
      sending = true;
      message = '正在确认举报…';
    });
    try {
      if (!recovering) {
        await unsentRevision;
        if (unsentError != null) throw StateError('举报草稿未能保存');
        if (!mounted || !sameSession) return;
        await widget.api.reportStore.save(widget.api.origin, owner!, widget.topicId, widget.postNumber, {
          'topicId': widget.topicId, 'postNumber': widget.postNumber,
          'ruleCode': rule, 'note': note.text.trim(), 'intentId': intent,
        });
        if (!mounted) return;
        setState(() => pending = true);
        recordFingerprint = await widget.api.reportStore.fingerprint(widget.api.origin, owner!, widget.topicId, widget.postNumber);
        if (!mounted) return;
      }
      if (!sameSession) {
        if (mounted) lockChangedSession();
        return;
      }
      await retireMatchingUnsent();
      if (!mounted) return;
      if (!sameSession) { lockChangedSession(); return; }
      Map<String, dynamic>? result;
      if (recovering) {
        final status = await widget.api.submissionStatus(kind: 'report', intentId: intent);
        if (!mounted) return;
        if (!sameSession) {
          lockChangedSession();
          return;
        }
        if (status['found'] == true) {
          result = status;
        } else if (status['found'] != false) {
          throw const FormatException('举报状态无法识别');
        }
      }
      result ??= await widget.api.reportFloor(
        topicId: widget.topicId,
        postNumber: widget.postNumber,
        ruleCode: rule!,
        note: note.text.trim(),
        intentId: intent,
      );
      if (!mounted) return;
      if (!sameSession) {
        lockChangedSession();
        return;
      }
      if (result['reportId'] is! String) throw const FormatException('举报回执无效');
      final reportId = result['reportId'] as String;
      try {
        await widget.api.reportStore.clearIfMatches(widget.api.origin, owner!, widget.topicId, widget.postNumber, intent);
      } catch (_) {
        // A later lookup can safely confirm the same receipt again.
      }
      if (!mounted) return;
      if (!sameSession) {
        lockChangedSession();
        return;
      }
      setState(() {
        pending = false;
        submitted = true;
        message = '已受理 $reportId。风评没有因此变化。';
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      if (!sameSession) {
        lockChangedSession();
        return;
      }
      if (!recovering && error.status >= 400 && error.status < 500 && error.status != 409) {
        try {
          await restoreRejectedUnsent();
          if (!mounted || !sameSession) return;
          await widget.api.reportStore.clearIfMatches(widget.api.origin, owner!, widget.topicId, widget.postNumber, intent);
          if (mounted && sameSession) setState(() => pending = false);
        } catch (_) { /* Keep the original request for safety. */ }
      }
      if (mounted) setState(() => message = pending ? '${error.message} 请保持内容不变后重试。' : error.message);
    } catch (_) {
      if (mounted) {
        if (!sameSession) {
          lockChangedSession();
        } else {
          setState(() => message = pending
              ? '举报结果尚未确认，请保持内容不变后重试。'
              : '无法保存待确认记录，举报尚未发送。请检查本机存储。');
        }
      }
    } finally {
      if (mounted) setState(() => sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: allowClose || (!sending && unsentWrites == 0 && unsentError == null),
      onPopInvokedWithResult: (didPop, _) { if (!didPop) closeReport(); },
      child: AlertDialog(
        title: Text('举报第 ${widget.postNumber} 楼'),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Text('举报进入站务队列。数学上的质疑请使用引用回复。'),
            const Text('举报草稿和结果未确认的举报会保存在本机，仅原账号可恢复。'),
            DropdownButton<String>(
              key: const Key('report-rule'),
              value: rule,
              hint: const Text('选择举报原因'),
              isExpanded: true,
              items: const [
                DropdownMenuItem(value: 'abuse', child: Text('辱骂或人身攻击')),
                DropdownMenuItem(value: 'spam', child: Text('垃圾信息')),
                DropdownMenuItem(value: 'unverified-batch', child: Text('未核实的批量内容')),
              ],
              onChanged: loading || storageError || sending || pending || submitted ? null : (value) {
                setState(() => rule = value);
                saveUnsentDraft();
              },
            ),
            TextField(
              key: const Key('report-note'),
              controller: note,
              enabled: !loading && !storageError && !sending && !pending && !submitted,
              onChanged: (_) => saveUnsentDraft(),
              maxLines: 3,
              decoration: const InputDecoration(labelText: '举报说明'),
            ),
            if (message.isNotEmpty) Text(message),
            if (unsentError != null && widget.api.token == null && lockedUnsentNote != null)
              TextButton(
                key: const Key('copy-unsaved-report'),
                onPressed: () async {
                  await Clipboard.setData(ClipboardData(text: lockedUnsentNote!));
                  if (mounted) setState(() => message = '未保存的举报说明已复制。');
                },
                child: const Text('复制未保存的说明'),
              ),
          ]),
        ),
        actions: [
          TextButton(onPressed: sending || unsentWrites > 0 ? null : closeReport, child: const Text('关闭')),
          if (!pending && !submitted && sameSession && (note.text.isNotEmpty || rule != null))
            TextButton(
              key: const Key('discard-unsent-report'),
              onPressed: sending || unsentWrites > 0 || unsentError != null ? null : discardUnsentDraft,
              child: const Text('清除草稿'),
            ),
          if ((pending || corruptRecord) && recordFingerprint != null)
            TextButton(
              key: const Key('discard-report'),
              onPressed: sending ? null : discardReport,
              child: const Text('清除本机记录'),
            ),
          TextButton(
            key: const Key('submit-report'),
            onPressed: loading || storageError || sending || submitted ? null : submit,
            child: Text(sending ? '提交中…' : pending ? '重试举报' : submitted ? '已提交' : '提交举报'),
          ),
        ],
      ),
    );
  }
}

Future<void> _blockAuthor(BuildContext context, String handle) async {
  final api = CommunityScope.of(context).api;
  final token = api?.token;
  final owner = _accountKey(api?.user);
  if (api == null || token == null || owner == null) {
    ScaffoldMessenger.of(context)
        .showSnackBar(const SnackBar(content: Text('请先登录。')));
    return;
  }
  bool current() => context.mounted &&
      identical(context.getInheritedWidgetOfExactType<CommunityScope>()?.api, api) &&
      api.token == token && _accountKey(api.user) == owner && !api.accountClosedLocally(owner);
  try {
    await api.blockUser(handle);
    if (context.mounted && current()) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('已屏蔽 $handle。公开页仍可阅读。')));
    }
  } on ApiException catch (error) {
    if (context.mounted && current()) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(error.message)));
    }
  }
}

void openDiscussion(
  BuildContext context,
  DemoBundle bundle,
  int topicId,
  int postNumber, {
  CommunityApi? api,
}) {
  _pushRestorableRoute(context, {
    'type': 'discussion',
    'topicId': topicId,
    'postNumber': postNumber,
  });
}

void openProblem(
  BuildContext context,
  DemoBundle bundle, {
  String uid = 'Q-A',
  int? returnTopicId,
  int? returnPostNumber,
  CommunityApi? api,
}) {
  _pushRestorableRoute(context, {
    'type': 'problem',
    'uid': uid,
    'returnTopicId': returnTopicId,
    'returnPostNumber': returnPostNumber,
  });
}
