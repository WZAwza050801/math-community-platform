# L128 当前代码演示入口

2026-11-27，Windows；Python 3.12 / uv，Node 22.23.2，Flutter 3.50.1 / Dart 3.14.0。本轮只使用新建本地合成数据库和测试账号，未上传或发布、未更改服务器及正式研究库。

## 实现和位置

- `community-web/start-demo-8999.cmd` 使用既有 `start-demo.ps1` 提供可重复启动入口；`community-web/README.md`、小程序和 App README 记录网站地址、三端连接、独立数据及适用范围。
- 原工程以 `start-demo.ps1 -Port 8999 -PublicHost localhost` 在后台启动（PowerShell PID 29092，监听进程 PID 32784；再次操作前应重新核对）。数据库 `%LOCALAPPDATA%\MathCommunityDemo\demo-8999.sqlite` 为本轮确认不存在后新建，数据留在本机；原 8000 和 8998 服务未重启或关闭。用户可访问 `http://localhost:8999`。后台启动无可见窗口；此后如服务未运行，可双击上面的启动文件并保留窗口。
- 微信开发者工具的演示端口仍为此前的 8998；需要在“我的 → 本机演示连接”输入 8999 并确认。切换需重新登录，原服务草稿保留在本机，未保存资料会清空。本轮未改变微信工具状态，也未在其界面实测 8999。
- Android 模拟器包 `community-mobile/app/build/app/outputs/flutter-apk/app-demo-8999-debug.apk` 连接 `http://10.0.2.2:8999`，SHA-256 `A6100D7DB0F2DEF09A905E63A078C91531073D8A03B98E923C60F114743CD238`。原 `app-debug.apk` 在构建前备份，构建后恢复且哈希一致；备份为同目录 `app-debug-before-l128.apk`。这些构建产物不进入 Git 快照；没有设备连接，本轮未安装 APK。
- 8999 与 8998 是不同数据库，同一合成账号的修改不会自动同步。浏览器 Cookie 按主机而非端口隔离，在同一浏览器分别登录 `localhost:8998` 和 `localhost:8999` 可能影响登录状态；使用不同浏览器个人资料可区分。

## 实测

- 用 `Get-NetTCPConnection` 确认 8999 空闲、数据库不存在后启动；`/health/live` 成功。重新执行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File community-web/start-demo.ps1 -Port 8999 -PublicHost localhost` 在端口占用时返回 1，监听进程保持不变。
- `uv run --locked --directory community-web python -` 使用独立 HTTPX 会话核查，`localhost:8999` 和 `127.0.0.1:8999` 首页均 200；新闻接口返回 2 条、首页显示 10 条热帖，讨论 `102#3`、问题 `Q-A` 和合成账号 `user-a` 可读。本人赞同状态接口返回 200；缺少会话校验的发表请求返回 403，确认本次运行已加载 L126/L127。测试会话随后退出。最初 HTTPX 受当前代理环境影响返回 502，改用 `trust_env=False` 后连接本机成功；这不是对用户浏览器代理设置的验证。
- 根目录执行 `. .\enter-community-env.ps1` 后，在 `community-mobile/app` 执行 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999`：构建成功；`adb devices -l` 没有连接设备。最初在 App 目录引用环境脚本时层级写错，随后从根目录加载成功。
- 未更改业务代码；本轮未重跑网站、小程序或 Flutter 全量测试。L127 网站 216 passed、跨端联验通过；小程序和 Flutter 最近全套及 Android 其他包见 L126。L127 的本地 Git 快照为 `be147ad`。

## 交接

本轮启动文件、三个 README 和本记录已同步到独立 `community-local-baseline` 并本地提交；提交号见根目录车道和进度表，二者与演示数据库及 APK 不进入快照。服务器检出不会自动同步。微信 8999 GUI、Android 包安装及两端真机、Mac/iOS、正式微信身份和真实论坛待验。
