# L57 总体核验依据链

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22、Flutter 3.50.1 / Dart 3.14.0、Android SDK；仅使用隔离 SQLite 和合成账号、数据。没有操作正式研究库或服务器检出。

## 完成内容与文件

- `community-web/site_app/db.py`、`read_api.py`、`writes.py`、`archive/importer.py`：总体核验决定记录同题依据；已接纳的形式化核验、独立评审或论文接收事件只有在总体范围且未被更正、来源有效时可以作为依据。必须由有独立权限的人员另作总体决定；作者声明、特例、论文接收本身都不自动将原题标为解决。多项依据须全部有效，独立决定分别计算。
- 依据、站内来源或讨论楼层撤下后重新计算状态；从已核验退回待核验时通知活跃档案编辑。外部地址只检查格式，没有实时核实；无地址来源仍需人工审核。保留历史但不向公开响应泄露隐藏依据编号。升级前未记录依据的总体决定保留时间线，但保守显示待核验。
- 批次切换和回退保留已导入的撤回记录；重号改写、依据缺失等冲突拒绝切换。无法自动恢复过去已经丢失的记录。
- `community-web/site_app/templates/staff_problem.html`、`problem.html`：编辑时明确核验状态和依据；公开页展示依据及失效状态。旧版运行进程没有新功能标记时，编辑表单关闭，提示重启服务。
- `community-web/tests/test_governance.py`、`test_html_flow.py`、`test_w08_archive.py`：覆盖权限、依据类型与范围、来源撤下、旧记录、批次回退、通知及旧进程表单保护。
- `community-mobile/miniprogram/utils/read_model.js`、`pages/problems/detail.wxml`、`test/evidence_display.test.js`，`app/lib/read_path.dart`、`app/test/widget_test.dart`：小程序与 Flutter 展示同一依据状态。`app/test/evidence_joint_test.dart`、`scripts/joint_acceptance.mjs` 扩展跨端联合测试；`contracts/README.md` 记录接口和限制。

## 实际验收

- 项目根目录加载 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：**78 passed**，1 条既有 Starlette 弃用提示。
- 小程序 `node --test`：**90 passed、1 skipped**；`community-mobile/scripts/wechat-local-check.ps1`：**16 个 WXML、22 个 JavaScript 检查通过**。这不是微信 IDE 完整工程编译。
- Flutter `flutter test`：**57 passed、2 skipped**（跨端用例由联合验收单独执行）；`flutter analyze`：无问题。`flutter build apk --debug`：成功；`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk` 大小 196951826 字节，SHA-256 `8EA55B0CDF780ADF362F3BD9CB11393EAA288BD6187083EE468067ED1E005751`。使用模拟器 API 地址 `http://10.0.2.2:8000`；未进行实体设备安装验收。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`。同一隔离数据库中，网站和小程序读取 Q-A 的总体决定 E5 及依据 E4；Flutter 撤回该依据后，三端均读到 `pending_verification`。同时验证同一合成账号、讨论 102 第 3 楼、来源 source-01 和相互可读的投稿。证据撤回使用具备对应权限的另一合成账号。
- 隔离 Chromium 实际操作：录入已接纳独立评审、基于它录入总体核验，公开页显示依据；撤回依据后页面显示待核验和依据不可用，历史保留。浏览器仅有既有 favicon 404；没有操作用户正在使用的演示进程。

## 限制与同步

- 旧的总体决定需要重新审查并补录依据；矛盾证据的争议状态与裁决流程尚待产品/站务决定。外部证据真实性和实时可达性未自动验证。此前丢失且没有留存的证据或撤回不能重建。
- 微信开发者工具当前窗口是另一项目，未切换；本项目完整 IDE 编译、运行时日志、模拟器、微信真机和真实 AppID 待验。WaterTian 工具配置状态见 L53；本地 MCP 当前可读取状态，不能据此声称已完成完整闭环。Android 真机、Mac/iOS、真实论坛及正式部署待各自条件。
- 用户本机 8000 演示服务未重启，仍运行旧版后端；方便时重启才能加载本轮规则与数据库迁移。修改文件逐项核对后同步独立 `community-local-baseline`，提交号见车道登记；无推送或正式部署。
