# L67 移动端发表前预览

日期：2026-11-26；Windows、Node 22、Python 3.12/uv、Flutter 3.50.1。使用隔离 SQLite 和合成数据。

## 修改

- `community-web/site_app/main.py`：正文预览接口在原有 HTML 外返回同一解析得到的 `blocks`，仍不写入数据库，响应禁止缓存。网站测试核对发表后的楼层结构与预览完全一致。
- `miniprogram/pages/composer/index.js`、`index.wxml`、`utils/read_model.js`：证明、质疑和退回修订增加正文预览，复用讨论正文的公式显示和源码回退；编辑、离页及换号时忽略旧请求，失败时保留正文。
- `app/lib/community_api.dart`、`read_path.dart`：Flutter 的证明、楼层回复和修订增加相同服务端结构的预览；按账号、会话和正文核对异步结果，预览不触发发表或跳转。
- `miniprogram/test/composer_preview.test.js`、`app/test/widget_test.dart`、`community-web/tests/test_math_web.py`：覆盖预览与发表一致、不发表、旧响应、草稿保护以及原有提交恢复；`contracts/README.md` 记录接口与旧版本限制。

## 本机验收

- 根目录执行 `. .\enter-community-env.ps1` 载入共享工具。网站 `uv run --locked pytest -q`：98 passed；一次依赖弃用警告。
- 小程序 `node --test test/*.test.js`：105 passed、1 skipped；`community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、26 个 JavaScript 检查无错误。新增测试分别先失败后通过。
- Flutter：`flutter test --no-pub --concurrency=1` 65 passed、2 个联验用例按设计跳过；`flutter analyze --no-pub` 无问题。原有测试根据新增按钮调整滚动操作后通过。
- `node community-mobile/scripts/joint_acceptance.mjs` 在独立服务运行两个联验用例并返回 `ok: true`，同账号、同问题、同讨论楼层和来源一致，Q-A 保持待核验。联验覆盖既有读写流程；移动端预览与新接口之间主要由接口及组件测试核对。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；APK 位于 `app/build/app/outputs/flutter-apk/app-debug.apk`，226405641 字节，SHA-256 `BAA5CC5992FB1E0A12373B89E637CAB584D53FAA9CC130E6D560CC8E9CF3DEE7`。

## 限制和交接

预览将草稿发送到当前配置的网站服务，服务只解析、不保存；仅测试环境，不应放入真实敏感数据。旧的 8000 演示进程未重启，可能不包含新增的 `blocks` 返回，移动端会提示预览暂不可用；需在方便时重新启动新版本服务。微信开发者工具当前打开其他工程，未切换或中断；数学社区在微信 GUI 中的完整编译、公式实际观感及真机仍待验。Android 本轮未安装新 APK，实体机和 iOS 待验。

本轮修改需逐项同步到独立的 `community-local-baseline` 并做本地提交；原目录、快照及服务器检出彼此不会自动同步，未推送或部署。
