# L95 合成附件公共阅读

日期：2026-11-27；Windows、Python 3.12 / uv.lock、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0。全部使用合成账号、合成图、合成 PDF 和隔离 SQLite。

## 修改

- 网站数据库增加小型附件表；新建演示库时将自制 PNG 与 PDF 附到 102 第 3 楼。`site_app/demo_attachments/` 的样例由本机生成，PDF 只含明确标注为演示的初等算式。
- `site_app/read_api.py` 和 `main.py`：公开楼层返回附件 ID、显示名、类型、大小和同源相对内容路径。每次读取内容都在同一查询中重新检查附件、楼层、讨论和专题公开状态；不可见为 404，无法核对论坛状态为 503。附件响应、讨论 JSON 与网页禁止缓存；内容响应附 nosniff、同源资源及 sandbox 策略。当前类型仅 PNG/PDF、单文件上限 2 MiB；没有上传或私有附件功能。
- `templates/discussion.html` 提供原楼层的附件链接；共用三份离线 JSON 同步附件元数据。离线夹具不含附件文件，小程序和 Flutter 目前没有附件打开界面。README、共用契约与 Mac 交接记录上述范围。
- `tests/test_public_attachments.py` 和跨端联合测试覆盖公开读取、内容类型、撤下、权限变化、论坛不可用及相同楼层编号。专项测试在实现前因字段和地址缺失失败，缓存测试在修改前因响应缺少 no-store 失败。

## 实际验证

- 根目录 `. .\enter-community-env.ps1`；网站目录 `uv run --locked pytest -q`：125 passed，1 条既有依赖弃用警告。
- 小程序 `node --test --test-reporter=spec`：202 passed、1 opt-in skipped；`community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、27 JavaScript，错误 0。
- Flutter `flutter test --concurrency=1 --reporter expanded`：155 passed、2 联验用例 skipped；`flutter analyze --no-pub` 无问题。联合测试单独运行。
- `node community-mobile\scripts\joint_acceptance.mjs`：隔离服务返回 `ok: true`，网页、小程序数据模型及 Flutter API 均读到 102#3 的 `demo-image-1`、`demo-pdf-1`；这不代表移动端已实现展示或打开。首次误在未执行环境入口的 shell 运行而因找不到 Flutter 失败，执行入口后重跑通过。
- 隔离 Chrome 无头会话显示网页第 3 楼的两个链接，并实际显示合成 PNG；`pdftotext` 可读出合成 PDF 的演示文字。无头浏览器 PDF 截图未显示页面，连同直接打开本地 PDF 对照也一样；不能据此宣称浏览器 PDF 视觉预览已通过。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功：`app/build/app/outputs/flutter-apk/app-debug.apk` 226502224 字节，SHA-256 `2BD6C854226D9E74302EB8ADD1B6BD678E9B91E4C3EB67E7E93F3BF2B199C9F6`；未安装到实体机。

## 限制和交接

样例只自动写入新建的演示数据库；旧演示数据库和已运行的 8000 服务不会自动更新。客户端打开、系统分享、选图、私人附件、短期授权、真实论坛附件、网页 PDF 视觉和微信 GUI/真机、Android 真机及 iOS 均未完成或未验；真实附件接入前须实现并实测论坛权限与文件存储，不能把此演示当作生产能力。项目文件逐项同步至独立 `community-local-baseline`，提交号见车道表；原工作目录、快照和服务器检出不自动同步，未推送、发布或修改正式研究库。
