# L161：申诉会话与重复回执（2026-11-28）

## 发现与修改

- 原 Cookie 申诉 API 和网页表单缺少会话校验；在浏览器换号后继续提交旧页面可能造成错误操作。`community-web/site_app/writes.py` 对网页表单和 Cookie API 校验当前会话，Bearer 调用保持兼容；个人风评及申诉响应禁止缓存。`templates/reputation.html` 添加会话令牌和旧后台能力保护；新增 `templates/appeal_error.html` 保存可复制的本次理由。旧后台先读到新模板时隐藏申诉表单，已打开的旧页面仍需保存并刷新。
- 同一处理决定已有申诉时，后台原有规则返回 `duplicate: true`，不会保存再次输入的理由；三端原先可能误称新理由已送达。网页明确显示“已有申诉，本次理由未另行提交”并保留可复制正文；小程序 `pages/me/index.{js,wxml}` 和 Flutter `app/lib/read_path.dart` 对已有申诉作同样提示，保留当前输入。没有更改“每个决定只创建一条申诉”的原规则，也没有把未送达理由写入服务器。
- 移动端核对申诉编号、是否重复及新申诉状态；不完整回执或网络/服务端错误提示结果未确认并保留理由。小程序提交中防止重复点击；两端若请求期间输入被修改，明确提示后续修改未提交。成功回执不再立即被风评刷新覆盖。理由只在当前页面内保留，并非跨重启持久草稿；换账号时按现有隐私规则清除。
- 修改网站 `site_app/writes.py`、`templates/reputation.html`、新增 `templates/appeal_error.html`、`tests/test_writing_csrf.py`、`tests/test_html_flow.py`；小程序 `pages/me/index.{js,wxml}` 和 `test/me_session.test.js`；Flutter `lib/read_path.dart`、`test/private_operation_race_test.dart`、`test/widget_test.dart`；`community-mobile/scripts/joint_acceptance.mjs` 追加重复回执核验。同步三端 README、`app/MAC_HANDOFF.md`、`community-mobile/ACCEPTANCE.md`、本记录、`acceptance/L161/` 截图和根目录车道/进度表。

## 实际验证

- Windows、Python 3.12 / `uv.lock`、Node 22、Flutter 3.50.1 / 项目 `pubspec.lock`；根目录 `. .\enter-community-env.ps1`。网站 `uv run --locked pytest -q`：**247 passed**，既有 Starlette 弃用警告 1 条。
- 小程序 `node --test --test-reporter=spec community-mobile/miniprogram/test/*.test.js`：**374 passed / 1 skipped**；随后扩充网络故障断言，最终 `me_session.test.js` **22 passed**。`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。真实开发者工具游客项目在 8996 受保护重新编译，运行进程替换并读取两条新闻；检查非零退出，日志采集到 4 条微信 `SdkReport` 的 `ERR_CONNECTION_CLOSED`，可能包含历史或重复项。本轮未在微信 GUI 中实际操作申诉，也未验微信真机或正式 AppID。
- Flutter 全量 `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：**266 passed / 2 跨端用例跳过**；随后完善网络不确定提示和补充专项，最终 `test/private_operation_race_test.dart` **19 passed**。`flutter --no-version-check analyze --no-pub` 最终无问题；中途一次分析发现缺少花括号，已修正并重跑。
- 根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验通过；隔离合成数据库核对同账号、Q-A、102#3、申诉原决定/调整结果，并确认第二份不同理由返回同一申诉编号及 `duplicate: true`。该项不等于本轮三端真实界面同时登录。
- 独立 Chrome 与 127.0.0.1:18961 合成站：切换账号后旧申诉表单被拒绝并保留理由；相同账号两个标签先后提交不同理由，第一份已提交，第二份显示已有申诉且未另行提交，第二份理由可复制。截图 `acceptance/L161/session-changed.png`、`duplicate.png`。没有观察到页面脚本异常，既有 favicon 请求 404；临时浏览器、服务和合成库已清理。
- Android 构建 `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8996` 成功；`app/build/app/outputs/flutter-apk/app-demo-8996-l161-debug.apk` SHA-256 `DCDF56226B4990025831407C3B8EC52FA11B4AF521EA7F8C3E544E6310ADC1B2`。原 `app-debug.apk` 已恢复并校验；`adb devices -l` 无设备，本轮无 Android 真机或模拟器 UI 验收。`10.0.2.2` 是 Android 模拟器访问开发机的地址，不适合直接用于实体机。

## 限制与交接

原 8996、8999 网站进程未重启，尚未加载本轮网页保护；保存工作后重启并刷新旧页面。较旧移动客户端仍可能误报重复申诉，须使用更新后的代码或安装新包。旧版服务的申诉回执若缺少 `duplicate` 标记，新移动代码只显示未确认，不猜测已送达。如何补充已有申诉理由和正式处置政策仍需产品决定；真实论坛、正式平台凭据、微信及 Android 真机、Mac/iOS、正式部署分别待相应条件。

原工程、本地 Git 快照和服务器检出互不自动同步；本轮源码、测试和记录核对后同步独立本地快照，提交号见根目录车道，APK 与临时数据不纳入快照；未推送或发布。
