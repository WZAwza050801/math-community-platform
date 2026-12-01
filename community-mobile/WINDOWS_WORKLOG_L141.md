# L141：Flutter 前后台阅读位置（2026-11-28）

## 本轮修改

- `app/lib/read_path.dart`：专题和搜索列表隐藏或暂停时，记录当前首个可见的公开讨论或搜索结果；返回前台按原来源、专题/查询及排序重读此前访问的页数，定位仍然公开的同一对象。恢复期间再次中断会保留待恢复位置，迟到的旧请求不会覆盖新结果。原对象撤下、分页失效或网络故障沿用既有提示和公开性检查，不展示过期正文。
- `app/test/community_position_test.dart`、`app/test/search_position_test.dart`：新增跨页重排、恢复请求中再次切后台及旧响应迟到、恢复时原对象撤下的控件测试。更新 App README、Mac 交接、验收页和项目进度表。
- 本轮覆盖仍存活的页面切换前后台，不包括进程销毁或重启后的专题/搜索列表位置持久化。公开内容以重读时为准，不是实时推送。

## 环境与实际结果

- Windows；`. .\enter-community-env.ps1`；Flutter 3.50.1 / Dart 3.14、Node 22，使用合成数据。
- 在 `community-mobile/app` 运行 `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：246 passed、2 项联合验收按设计跳过。`flutter --no-version-check analyze --no-pub`：No issues found。
- 工作区根目录运行 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过、隔离合成站 `ok: true`；三端同账号、问题 Q-A、102#3 和来源一致，撤回证据后问题保留待核验状态。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功；本轮包 `app/build/app/outputs/flutter-apk/app-demo-8999-l141-debug.apk`，SHA-256 `CBEADCE2D2DCA8D030973A7B765509767A3B8D92F8891864A303EB8F09614D8E`。原有 `app-debug.apk` 构建前备份，构建后已恢复并核对原 SHA-256 `CB00B606C3B6D118B60A3062E55B7E26C2C5B467A9ADCC4556E334D22C5599E4`；额外备份留在系统临时目录 `math-community-l141-preserved-app-debug.apk`。
- Android 35 的 `app01-poc` 以只读叠加层运行并临时设置 1080×1200：数论专题滚动后切至系统主页、等待约 3 秒再打开 App，原首个可见讨论“紧性假设是否还能省去”仍可见；搜索 `1` 滚动后同样切后台并恢复，原先可见的新闻结果仍可见。模拟器已确认归属后关闭，设备原有持久数据未改。数据不足以做跨页 GUI 实测；跨页和撤下由上述控件测试覆盖。初次极快切回时原条目可见但位置靠下，未将其计为相同对齐精度的验证。

## 交接与限制

- 没有连接实体 Android 手机，Android 实体设备与系统差异、iOS/Mac、微信真机和正式身份仍需各自验收。启动包中的 `10.0.2.2` 为 Android 模拟器访问本机地址，不能直接用于实体手机。
- 小程序本轮未改，沿用 L140 的 350 passed/1 skipped 和实际游客工具结果；工具统计网络错误仍存在。网站代码未改，合成站联合验收重新通过。
- 代码原目录与独立 `community-local-baseline/` 及服务器检出不会自动同步；本轮相关源码和记录需人工核对后同步本地快照，不上传服务器或公开发布。快照编号见根目录车道与进度表。
