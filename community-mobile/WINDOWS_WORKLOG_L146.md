# L146：Flutter 新主题的可选问题关联（2026-11-28）

## 修改

- 对照 W18 核对新问题发表，发现 Flutter “我的”发帖固定发送 `problemUid: Q-A`：即使提出新问题也会关联示例问题。`app/lib/read_path.dart` 加入可选问题编号，留空发送 null，并将界面文案改为“主题”；旧有用户编号、正文、关联及提交状态随草稿保存。
- `app/lib/account_draft_store.dart` 兼容旧五字段草稿与新增编号的草稿；旧草稿此前固定发送 Q-A，恢复时明确显示 Q-A，避免待确认提交的重试改变原对象。输入框在提交中或结果待确认时禁用；查询原提交结果后才决定是否重试。关联不改变数学问题的核验状态。
- `app/test/account_draft_navigation_test.dart` 验证新主题无默认关联、旧版不确定提交按原 Q-A 和原意图重试、指定 Q-B 随待确认草稿重启恢复；`app/test/widget_test.dart` 随新增输入项调整滚动定位并继续验证引用通知、退回稿和重复提交。

## 环境与结果

- Windows；根目录 `. .\enter-community-env.ps1`；Flutter 3.50.1 / Dart 3.14，使用项目已有锁文件和依赖。`flutter --no-version-check test --no-pub --reporter expanded`：257 passed、2 项联验另跑；`flutter --no-version-check analyze --no-pub`：No issues found。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验通过、隔离合成数据库 `ok: true`，同一账号、讨论及档案一致，撤回总体证据后 Q-A 待核验。该联验未使用本轮新增界面提交新问题，新增行为由控件测试覆盖。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功。另存 `app/build/app/outputs/flutter-apk/app-demo-8999-l146-debug.apk`，SHA-256 `BCC4CA7C83A3509630546AF6E086B9B257E70A71A8893B7B1D080F9C399BEC13`；构建后恢复原 `app-debug.apk`。此地址面向本机 Android 模拟器，不可直接供实体机访问。
- `adb devices -l` 未发现连接设备；本轮未运行 Android 模拟器或 iOS，设备上的键盘、布局和旧版升级须另验。此前的小程序 360 passed/1 skipped、网站 216 passed 沿用 L145/L143，未在本轮重跑。

## 后续与同步

- 新问题可作为主题发表，尚无本轮新增的自动建档或主题分类；网站和小程序仍存在“发表证明”的入口文案，需继续对照 W18 完善。已编目问题可由档案编辑手动关联原讨论；不得据此推断问题已解决。
- 原目录、独立 `community-local-baseline/` 和服务器检出不自动同步。本轮相关源码与记录需核对后同步本地快照；未推送 GitHub 或部署服务器。具体快照号见根目录车道登记。
