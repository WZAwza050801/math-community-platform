# L61 行内代码与公式边界

日期：2026-11-26。Windows、Python 3.12 / uv、Node 22、Flutter 3.50.1，使用合成夹具和隔离 SQLite。

## 修改

- `community-web/site_app/textutil.py`：识别块级公式时先跳过同一段落中的行内代码，避免代码中的 `$$…$$` 被拆成数学公式；独立块级公式和围栏代码保持原样。
- `community-mobile/miniprogram/utils/read_model.js`、`app/lib/read_path.dart`：移动端对应阅读逻辑也保护行内代码中的分隔符；移动端仍显示公式源码，本次不声称已实现移动端数学排版。
- `community-web/tests/test_math_web.py`、`community-mobile/miniprogram/test/read_model.test.js`、`app/test/widget_test.dart`：使用同类混排样例覆盖行内代码、块级公式、代码块和金额；网站另检查跨段落未闭合反引号不会遮蔽独立公式。

## 验收

- 加载项目环境后网站 `uv run --locked pytest -q`：**89 passed**，1 条既有 Starlette 弃用提示。专项测试先复现行内代码被拆开，再验证修复。
- 小程序 `node --test`：**91 passed、1 skipped**；`community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、22 个 JavaScript，错误 0。专项测试修复前后分别失败和通过；这不是微信开发者工具整工程验收。
- Flutter `flutter test --concurrency=1`：**58 passed、2 skipped**（联合用例单独运行）；`flutter analyze`：无问题。`flutter build apk --debug --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；`app/build/app/outputs/flutter-apk/app-debug.apk` 大小 196951826 字节，SHA-256 `FC5D6700FBF2D0C2D29EF06DA8C357DFC1C4C1CD964A8F6F89BD1E3E9CED2D2D`。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同一隔离站内账号、讨论 102#3、问题 Q-A 和来源一致，依据撤回前三端已核验、撤回后三端待核验。

## 限制与交接

本次只修复已经支持的语法边界，不表示三端已实现完整 Markdown、公式或附件渲染；小程序/Flutter 数学排版、微信 GUI/真机和 Android 真机仍待验。用户 8000 旧演示进程未重启，更新后端需在合适时机重启。相关文件逐项核对同步独立本地 Git 基线，提交号见车道；未推送或修改服务器及正式研究库。
