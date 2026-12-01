# L120：最新版独立本机演示入口

## 内容与位置

- 修改 `community-web/start-demo.ps1`，允许仅选择 `localhost` 或 `127.0.0.1` 作为公开主机；新增 `community-web/start-demo-8998.cmd`，并更新网站、小程序和 App 的 README。
- 新建仅含合成夹具的 `%LOCALAPPDATA%\MathCommunityDemo\demo-8998.sqlite`，供新版服务持续使用。启动前确认该文件不存在；已有 8997 数据库和 8000 服务均未改动。数据按端口分开，彼此不自动同步；不能把演示内容当真实研究结论。
- 2026-11-27 通过 `start-demo.ps1 -Port 8998 -PublicHost localhost` 后台启动，启动 PowerShell PID 6104、监听进程 PID 4872；供用户预览，退出前须重新核对进程。网站地址 `http://localhost:8998`；小程序开发工具连接 `http://127.0.0.1:8998`。两个主机名指向同一服务和数据库。
- 网站使用 localhost 以便与此前使用 127.0.0.1 打开的旧站分开登录；Cookie 不按端口隔离，其他 localhost 站点与本演示的登录可能互相影响。已通过独立 HTTPX 客户端验证登录和退出，未在用户 Chrome 中验证浏览器交互。
- 微信开发者工具 Nightly 2.01.2601082 的游客工程中，实际操作“我的 → 本机演示连接”，点击原生确认按钮，将保存端口从 8000 改为 8998；切换前没有社区会话或草稿。切换后实际查看新闻页，读取到两条合成新闻。当前保存的端口保留为 8998，用户可通过同一入口改回 8000。
- 构建 `community-mobile/app/build/app/outputs/flutter-apk/app-demo-8998-debug.apk`，仅供 Android 模拟器；原 `app-debug.apk` 已恢复为连接 8000 的版本。两者为本地生成物，不进快照。

## 环境与结果

- 在工作区根目录执行 `. .\enter-community-env.ps1`，网站使用锁定的 Python 3.12 / uv 依赖；Flutter 3.50.1 / Dart 3.14.0。
- 8998 与原 8000 健康检查成功；8998 首页含 2 条新闻和 10 条热帖，生成 localhost 链接。HTTPX 用合成账号 `lin.an@campus.example` 登录后访问本人举报页与接口成功，接口响应为 `private, no-store`，退出后接口返回 401；旧 8000 对该新增接口返回 404，确认旧进程尚未载入新版。
- 占用 8998 时再次运行启动脚本返回 1 并提示现有服务，未停止服务或重建数据库；`-PublicHost external.example` 被参数校验拒绝。首次探测脚本误用 PowerShell 只读变量 `$HOME` 而失败，改用独立变量后复测通过；未改变环境变量。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8998` 成功，8998 APK SHA-256：`1F2F42C3B341E3EF4E02BE761EC64372D9DFC0165941CD0DA8CE525967A7B619`；恢复的 8000 APK SHA-256：`D30EBD4020B49A0D04F3227A9EF28F81D699F5CB4CE9028EECF3C80A6FC04ECE`。
- 只读 Android 35 AVD `app01-poc` 使用新 APK 成功加载首页、登录合成账号，实际打开“我的举报”并显示“还没有举报记录”，服务端记录该接口 200；退出登录后关闭本次模拟器。启动后立即查询进程曾因尚未完成启动返回 1，随后确认应用进程和实际页面正常。
- 本轮只改变演示入口和文档，未重复全量测试；L119 网站 201 项、小程序 293 项及 Flutter 197 项、Android 构建与跨端联验结果见 L119。8998 启动、HTTP、微信实际页面及 Android 模拟器为本轮额外验收。
- 本轮只读查询 `wechat_ide(status)`：WaterTian MCP 0.9.22 可用，识别项目和 CLI，Service Port 启用；当前端口未检测到可用官方内置 MCP。`jiawei686/wechat-dev-mcp` 未安装或配置。MCP 的 automator 自动连接此前未验证成功，不能称完整自动化闭环；实际 GUI / CDP 验证见 L108、L114 和本记录，小游戏未验。

## 后续与同步

用户可直接打开 `http://localhost:8998` 或在微信开发者工具查看 `math-community`；服务停下后再双击 `community-web/start-demo-8998.cmd`。网页演示账号口令为 `fixture-password`。实体 Android、微信真机、正式 AppID、域名、Mac/iOS 和正式部署均未通过本轮验证。模拟器地址 `10.0.2.2` 不适用于实体手机。

原工程修改及本记录需逐文件同步独立的 `community-local-baseline` 本地 Git 快照；APK、数据库、机器状态及根目录车道/进度文档不纳入快照。服务器和 GitHub 不自动同步，本轮不推送或部署。
