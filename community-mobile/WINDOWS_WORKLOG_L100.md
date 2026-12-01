# L100 提交重试与目标一致性

日期：2026-11-27。Windows，Python 3.12、Node 22、Flutter 3.50.1；仅使用合成账号和隔离 SQLite，未连接正式服务器或真实研究数据。

## 问题与修改

- 修复前使用真实隔离 API 复现：同一账号在回复、修订、主题审核、申诉复核、问题事件五类操作中，对不同路径目标重复使用同一个请求标识和请求体，服务端会返回第一个目标的成功回执。专项测试 5 项均因返回 200 而非预期 409 失败。
- `community-web/site_app/writes.py`：重放先前回执时，检查回执中的讨论、申诉或问题标识与当前请求目标一致；不一致返回 `409 intent_conflict`。不改变既有请求哈希和回执格式，原目标仍可重试已有回执；其他目标不会新增数据。`tests/test_intent_targets.py` 覆盖五类操作的成功、正常重试、跨目标冲突及另一目标不变。
- `community-mobile/miniprogram/pages/composer/index.js` 和 `app/lib/read_path.dart`：提交或查询回复、修订回执时核对当前主题，不一致或无主题时保持待确认状态和草稿，不显示成功；正常回执按原流程完成。两个 `intent_target_recovery` 专项各覆盖回复/修订、查询/直接提交及正确/错误主题，共各 8 项；修复前各有 4 项错误主题用例复现误报，修复后专项通过。
- `community-web/README.md`、`community-mobile/contracts/README.md` 和两端 README、`app/MAC_HANDOFF.md` 更新规则和交接。

## 测试

项目根目录执行 `. .\enter-community-env.ps1`：

- `community-web` 下 `uv run --locked pytest -q`：135 passed，1 条已有依赖弃用警告。
- `community-mobile/miniprogram` 下 `node --test --test-reporter=spec`：226 passed、1 opt-in skipped；`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、29 JavaScript，错误 0。这不是微信 IDE 整工程编译。
- `community-mobile/app` 下 `flutter test --no-pub --concurrency=1 test/intent_target_recovery_test.dart`：8 passed；`flutter analyze --no-pub` 无问题；`flutter test --no-pub --concurrency=1 --reporter expanded`：169 passed、2 项联合验收跳过。
- 首次 Flutter 全量测试有 1 项旧测试失败：其模拟回复缺少实际 API 返回的 `topicId`。在 `app/test/widget_test.dart` 中补齐该字段后，该用例单独重跑通过，再次运行完整测试 169 passed。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功。`app/build/app/outputs/flutter-apk/app-debug.apk` 226,512,652 字节，SHA-256 `7B7C08AF346697BEF7871C784B8508887B6F4570962FD08CEFFC7B9F5AF7F080`；`adb devices` 未显示设备，未安装本轮 APK。
- 完成修改后运行 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验均通过；同一合成账号、讨论 102 第 3 楼、Q-A、来源和附件元数据一致，Q-A 结果保持 `pending_verification`。该脚本不等于微信 GUI 或实体机实测。

## 限制和交接

微信开发者工具当前打开其他项目，未切换；数学社区的微信 IDE 完整编译、模拟器、真机仍待验。Android 实体设备与 Mac/iOS 尚待验。测试模拟了丢失回执，不等于真实网络故障或真实论坛验收。运行中的旧网站进程不会自动加载代码；查看最新行为时应使用新进程，勿中断其他服务。

异常回执会保留并锁定待确认草稿；目前没有专门的“核对后重新生成请求标识并保留正文”恢复流程。需先核对原请求是否实际完成，再设计显式恢复，避免重复发表；不能把反复查询当作已解决冲突。

本车道相关项目文件需逐项同步至独立的 `community-local-baseline`，最终提交号见 `SESSION_LANES.md`。原工程、快照与服务器检出不会自动同步；未推送、上传或发布。
