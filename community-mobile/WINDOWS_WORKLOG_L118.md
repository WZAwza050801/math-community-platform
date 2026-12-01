# L118 本人举报记录与通用处理进度

2026-11-27，Windows，Node 22.23.2、Python 3.12/uv、Flutter 3.50.1；微信开发者工具 Nightly 2.01.2601082 游客项目、基础库 3.18.1。仅使用合成账号与独立临时 SQLite，未上传或发布。

## 问题与实现

举报成功后仅当前页面保留编号，离开后用户难以再找到自己的回执。新增仅限本人查询的 `GET /api/v1/me/reports`，和网页 `/account/reports`、“我的举报”入口，以及小程序/Flutter 的本人举报列表。

- 查询只返回本人举报编号、主题和楼层编号及 `processing`/`processed`/`unknown`。已成立与关闭统一为“已处理”，不公开举报说明、举报类别、站务理由、具体处理结果或扣分；成功及认证失败均禁止缓存。网页每条可进入既有本人回执，移动端可打开原楼层并由讨论接口重新检查是否公开。
- 小程序在“我的”加载本人记录、支持失败重试；Flutter 提供“查看我的举报”。换账号、服务变化、离页、过期会话和迟到响应均不得展示上一账号的记录。移动客户端丢弃接口返回的额外字段。未知状态显示待核对。
- 网站 `test_governance.py` 对成立和关闭分别验证同一通用状态、私有字段不返回、另一个账号和未登录不可读取；`test_html_flow.py` 验证页面、本人回执与换号隔离。小程序 `me_reports.test.js` 和隔离站、Flutter widget 与账号切换测试覆盖状态与撤下回查，跨端脚本在合成举报处理后由 Flutter 读回通用状态。

## 实际验收

- `. .\enter-community-env.ps1` 后，网站 `uv run pytest -q`：199 passed、1 条已有第三方弃用警告；小程序 `node --test community-mobile/miniprogram/test/*.test.js`：293 passed、1 skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。
- Flutter `flutter test --no-pub --concurrency=1`：197 passed、2 跨端用例跳过；运行期间补充了仅保留必要字段的映射和静态格式，最终代码的举报 widget 专项随后通过。`flutter analyze --no-pub` 首次发现格式提示，修复后无问题。
- `node community-mobile/scripts/joint_acceptance.mjs` 两项 Flutter 跨端联验通过，包含同一合成举报处理状态、账号和 Q-A/102/3 一致性；非真实论坛和身份。
- 微信开发者工具连接独立 18958 站，合成账号实际提交举报，站务关闭后小程序显示由“处理中”变为“已处理”，从列表进入 102/2。首次立即读取渲染层未看到编号，等待页面异步刷新后重新测试通过。此次通过 CDP 调用页面方法并读取渲染文本，不等于人手逐次点击或真机验收；最终字段白名单随后由专项测试验证。临时会话已清除、恢复 8000，18958 服务停止。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；APK 226,543,208 bytes，SHA-256 `D29F725A7298801AA5B9E9753968679A6AC3C3D5DA6AC9E8217626DF6CB4012C`。上一 APK 保存在系统临时目录 `community-l118-previous-debug.apk`。本轮没有 Android 实体机或该新包的 AVD 安装回执。

## 交接

现有 8000 演示站未重启，仍运行旧后台；新的举报记录接口需在方便时重启网站服务才可从该站使用。当前列表未分页，正式高数量场景需另行设计。真实论坛、微信体验版和真机、Android 实体机、Mac/iOS、正式处置政策仍需各自条件。

`community-web` 和 `community-mobile` 为原工作目录；本轮源码、测试与交接已同步到独立 `community-local-baseline` 并校验 SHA-256。服务器检出不会自动更新；未推送、未修改服务器。
