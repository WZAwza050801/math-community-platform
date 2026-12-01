# L121 三端回归与当前交接

2026-11-27，Windows 原工程；在工作区根目录执行 `. .\enter-community-env.ps1`。实测 Node 22.23.2、uv 0.10.12、Python 3.12.13、Flutter 3.50.1 stable / Dart 3.14.0。测试使用临时 SQLite 和合成数据；没有修改服务器、正式研究库或上传平台。

## 本轮结果

- `community-web`：`uv run --locked pytest -q`，202 passed，1 条既有 Starlette/httpx 弃用警告。
- `community-mobile/miniprogram`：`node --test test/*.test.js`，293 passed、1 项 opt-in 跳过。根目录运行 `community-mobile/scripts/wechat-local-check.ps1`：17 个 WXML、2 个 WXSS、30 个 JS，错误 0；`test-wechat-local-check.ps1` 验证有效文件通过及损坏的模板、样式、导入和脚本被拒绝。它们不等于完整 IDE 编译或真机测试。
- `community-mobile/app`：`flutter test --no-pub --concurrency=1 --reporter expanded`，197 passed、2 联验项跳过；`flutter analyze --no-pub` 无问题。两项通过下面隔离联合验收另跑。
- 工作区根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`。临时站点上网站、小程序逻辑和 Flutter 核对同一合成账号、Q-A、102#3、来源、双方发表、公开图片、举报复核及证据变化；特例或提交不自动解决原题，示例问题在对应步骤仍为 `pending_verification`。此为接口与 Flutter 测试，不代表三台实体设备的 GUI 验收。
- 现有 8998 服务执行 `COMMUNITY_ORIGIN=http://127.0.0.1:8998` 的 `node community-mobile/scripts/cross_check.mjs`：`ok: true`，十个热帖、102#3、Q-A 和 source-01 对照通过。这一步只读取演示站；原 8000、8998 服务均保持运行。
- `community-mobile/app`：`flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功。`app-debug.apk` 226543497 字节，SHA-256 `D30EBD4020B49A0D04F3227A9EF28F81D699F5CB4CE9028EECF3C80A6FC04ECE`，与本轮构建前一致；先前 APK 备份在系统临时目录。L120 的 `app-demo-8998-debug.apk` 保留，SHA-256 `1F2F42C3B341E3EF4E02BE761EC64372D9DFC0165941CD0DA8CE525967A7B619`。两个模拟器地址不能直接用于实体手机。

## 修改与限制

- 更新 `community-mobile/ACCEPTANCE.md` 当前入口，明确其后内容是历史记录；更新根目录 `社区项目进度总表.md` 的测试快照、W02、M01 和变更记录及 `SESSION_LANES.md`。本轮未修改业务源码，沿用 L120 的微信工具界面及 Android 模拟器验收，没有新作真机验收。
- 真实微信登录与正式 AppID/域名、实体 Android 和微信真机、Mac/Xcode/iOS、真实论坛与邮件、服务器环境及正式治理政策仍需相应条件；iOS 交接见 `app/MAC_HANDOFF.md`。游客编译、临时接口联调、模拟器及单元测试分别记录，不能互相替代。
- 演示站目前为 `http://localhost:8998`，演示账号 `lin.an@campus.example`，密码 `fixture-password`；只使用合成数据。L120 记录了独立数据库和启动/停止注意事项。
- 原工程与 `community-local-baseline` 为独立副本；`ACCEPTANCE.md` 和本记录需要同步至本地 Git 快照。根目录工作表、生成 APK、本机演示数据库和系统缓存不在快照内；服务器检出不会自动同步，不推送。
