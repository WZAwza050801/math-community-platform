# L54 本地讨论发表限制与申诉

日期：2026-11-26。Windows；Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1；只使用隔离临时 SQLite 和合成账号。

## 修改与规则

- 修复原处理决定接受 `restrictionKind=posting` 但不执行的问题。站务在举报成立时可选限制讨论主题、回复及退回稿重交，期限可留空或使用明确的 UTC 时间；关闭举报、错误类型、无效或已过期限不能产生限制。限制期间保留阅读、举报和申诉，新闻线索提交不受此项讨论限制。
- 限制在每次写入事务内根据独立处理决定、截止时间和申诉结果计算：两项处罚并存时撤销其中一项不会解除另一项；时间到期或独立复核撤销后仅该项结束。先重放已成功的同一请求，再检查新发表权限，避免因为后续限制而丢失之前提交的回执。
- 防止历史仅被记录、实际上未执行的标记在升级后突然生效：`decisions` 新增默认关闭的 `restriction_enabled`，幂等升级保留旧记录；新决定明确勾选时才启用。本人或有权限站务的私有风评接口提供 `restrictionEnforced`、`restrictionActive`、`expiresAt`；网页、小程序和 Flutter 展示状态，不根据缺失字段猜测。
- 网页站务面板可设置限制和期限；受限制回复时保留输入内容、请求标识并禁止缓存。修改 `community-web/site_app/writes.py`、`site_app/db.py`、`site_app/templates/moderation.html`、`reputation.html`、`reply.html`、`tests/test_governance.py`、`tests/test_html_flow.py`；`community-mobile/contracts/README.md`、`miniprogram/pages/me/index.wxml`、`miniprogram/test/me_session.test.js`、`app/lib/read_path.dart`、`app/test/widget_test.dart` 及本记录。车道与进度总表同步更新。

## 验收

- 根目录 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：**58 passed**，1 条既有 Starlette 弃用提示。新增测试先在旧实现复现未限制、无效期限被接受、历史记录升级即生效和回复草稿丢失；修复后覆盖两项限制、两次独立撤销、到期、非法类型和期限、旧库重复升级、受限期间阅读/举报/申诉、已提交请求重放，以及网页表单和草稿保护。
- 小程序 `node --test`：**89 passed、1 skipped**；`wechat-local-check.ps1`：**16 WXML / 22 JS，错误 0**。Flutter `flutter analyze` 无问题，`flutter test --concurrency=1`：**56 passed、1 skipped**，包括风评限制状态控件测试。跳过的跨端项由下面的联合验收单独执行。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`；同一合成账号、102#3、Q-A 和 source-01 在网站、小程序与 Flutter 联合路径一致，问题仍为待核验。该联合脚本不单独覆盖新的跨端限制操作，限制执行由共用后端回归与客户端展示测试验证。
- 隔离 Chromium 和独立临时网站实际完成会员举报 → 站务勾选限制 → 当事人无法回复但草稿保留 → 当事人申诉 → 另一站务撤销 → 当事人看到限制结束并可回复。仅浏览器原有 favicon 404；临时浏览器与 8994 测试服务已关闭。用户 `127.0.0.1:8000` 原演示进程未重启，需在适当时机重启才能加载新后端和旧库兼容升级。
- Android 使用 App README 中 Flutter/Pub 镜像，在 `community-mobile/app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**。APK `app/build/app/outputs/flutter-apk/app-debug.apk`，196,951,826 字节，SHA-256 `B568182E778EEB7FFC055635FA8D71813870C42E85777603DAB3BB2E509E3420`；模拟器地址为 `10.0.2.2:8000`，实体 Android 未验。

## 限制与同步

这是一套本地演示规则；正式论坛、站务辖区授权、处罚范围和持续时间政策、申诉改分仍待产品/站务决定及真实接入。微信开发者工具中的本工程完整编译/模拟器、微信和 Android 真机、Mac/iOS 仍待独立验收。上述项目文件逐项核对后同步至独立 `community-local-baseline`，提交号见车道；没有推送、修改服务器检出或正式研究库。
