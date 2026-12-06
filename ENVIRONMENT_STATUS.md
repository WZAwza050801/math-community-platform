# Windows 开发环境整理回执

> 2026-12-06 L188：node01 数学研究平台 DB 已从 47,202 增至 ********74,973******** 问题（ICM Conjectures 2,898 + TCS500 500 + QIQCOP Zoo 240），source_datasets 33→36。B 级源进度 19/46。

> 2026-11-28 L171：`node01` 已在 `~/Wholeworks/wanganan/math-research-platform/deploy/current` 启动数学社区测试服务，当前发布 `05b26d8`，仅监听 `127.0.0.1:18640`。SQLite 使用独立 WAL 数据库，健康与就绪检查通过。每小时备份已启用，已把含 100 个合成账号和 100 条对应回复的快照恢复到新库，并用新库启动服务通过小程序共用接口内容核对。真实邮箱发信、校园 HTTPS 入口、导入已批准试读数据及最后登出或重启后的持续运行仍待验。运维步骤见 `community-web/ops/staging/README.md`。

> 2026-11-28 L164：最新后台的独立合成演示运行在 `http://127.0.0.1:8995`，双击 `community-web/start-demo-8995.cmd` 可在停止后重启；微信开发者工具游客项目已连接 8995。此前 8996、8999 服务和数据保留，不自动同步。详细结果见 `community-mobile/WINDOWS_WORKLOG_L164.md`。

> 2026-11-28 L155 更新：最新版社区的独立合成演示运行在 `localhost:8996`，双击 `community-web/start-demo-8996.cmd` 可重启；微信开发者工具游客项目已连接该端口。原 8999 服务和数据库保留，两个演示不自动同步。最新 Android 模拟器包与验收详见 `community-mobile/WINDOWS_WORKLOG_L155.md`；以下为对应日期的历史回执。

2026-11-25。环境整理按 `PROJECT_GOVERNANCE.md` 的草案执行。L9 登记为其他会话的工作目录，以下验证使用 `environment-validation/` 隔离副本。

## 本机工具入口

PowerShell 在项目根目录执行 `. .\enter-community-env.ps1`，当前会话将优先使用 `C:\DevToolchain\Flutter\bin` 和 `C:\DevToolchain\Node22`。此入口不修改用户或系统 PATH。Flutter 3.50.1 / Dart 3.14.0、Node 22.23.2 和 npm 10.9.8 均已检查；原 D 盘安装保留供既有路径使用。Android SDK 在用户目录的 C 盘标准位置，Flutter doctor 识别 SDK 36 与 JDK 21。

## 首轮隔离副本验收

- 网站以 `uv sync --locked --python 3.12` 恢复环境，Python 3.12.13；`uv run --locked pytest -q` 为 29 passed，另有 Starlette 弃用提示。
- 微信小程序用 C 盘 Node 执行 `node --test test/read_path.test.js test/client_state.test.js test/participate.test.js`，9 passed。
- App 使用 C 盘 Flutter 执行 `flutter pub get --enforce-lockfile` 和 `flutter test --concurrency=1`，6 passed。验收前后 Flutter 和网站锁文件与原工程哈希一致。
- Windows Android SDK 检查通过。隔离副本 debug 构建未通过：在线构建长时间等待时中止，Flutter doctor 对 Google Maven 网络检查超时；离线重试报告 Flutter Android 引擎等依赖缺少对应缓存。原工程历史 debug APK 不能作为本轮构建通过的证明。

网站有一项测试直接引用同级 `open_problem_db/public_export/sample_public_export_v0.jsonl`。隔离副本补入该公开试样后测试通过；未来仓库切分或干净检出需要明确提供该测试输入。`community-web/.python-version` 的 3.12 声明目前只在验收副本中，原工程仍需由 L9 接手或交接后补齐。

## 首轮遗留事项

- L9 原工程尚无 Git 仓库，本次是源码隔离副本验证，非指定提交的干净检出。仓库、共享范围及备份安排待确定。
- 微信开发者工具、AppID 与真机验收，Android 真机，以及 Mac/Xcode、iOS 模拟器与真机仍待实际执行。
- 安装有网络访问能力后重新验证 Android 构建；切换机器级 PATH 或移除旧工具前核对其他项目引用。

## 2026-11-25 后续接手

- 社区网站原工程已补充 `.python-version`（3.12）；网站、小程序和 App 的 README 已写明工具入口、锁文件恢复与测试命令。网站 W07 的跨目录公开试样也已记入说明。
- 已建立 `community-local-baseline/` 本地 Git 快照，包含三个社区目录和 W07 公开试样；仓库版本为 `20d8b54`。`BASELINE.md` 标明这是一份独立快照，不与原工作目录自动同步。没有配置远端。Gradle Wrapper 已纳入版本管理。
- 从该 Git 仓库干净检出，在 Windows 用 C 盘共享工具恢复依赖后，网站 29 passed、小程序 9 passed、Flutter 6 passed。先恢复网站环境，再执行依赖网站进程的小程序和 Flutter 测试。
- Android 使用 C 盘 Flutter 与 Android SDK，在干净检出通过 Gradle `assembleDebug`，使用阿里云 Google/Central 和 Flutter 中国镜像；SDK 管理器安装了 CMake 3.22.1。该镜像是可选的，入口见 App README。真机尚未验收。
- 微信工具与 AppID、Mac/Xcode 和 iOS 实测仍待具备相应设备及平台条件。GitHub 仓库可见性与协作者范围待决定，研究资料和参考截图应在外发前核对范围。

## 2026-11-25 服务器与跨平台工作区

- Termius 和 SSH `node01` 指向同一台 Linux 服务器。新建 `/home/user/Wholeworks/wanganan/math-research-platform/`，其中 `source/` 是社区本地基线 `20d8b54` 的独立 Git 检出，Git bundle 留在工作区。`runs/`、`data/`、`backups/` 供该工作区使用，默认权限仅用户可访问。服务器 README 记录了启动与边界。
- 服务器复用 `/usr/bin/python3` 3.12.3 和已有 `~/.nvm/versions/node/v22.23.2/bin/node`，新增用户级 `~/.local/share/devtools/uv/bin/uv` 0.10.12。进入服务器后运行 `. /home/user/Wholeworks/wanganan/math-research-platform/env.sh` 选择 Node 和 uv；`source/community-web/.venv` 根据 `uv.lock` 恢复。网站测试 29 passed，测试客户端 `/health/live` 返回 HTTP 200。小程序 Node 测试 9 passed，但测试结束后子进程清理不完整，临时 uvicorn 已手动停止，自动化前需修复。
- Windows 负责网站、后端、微信和 Android 日常开发；Mac 负责 Xcode 和 iOS 验收；服务器负责 Linux 测试、独立数据处理及未来受控部署。Mac 目前未连接，不能宣称其工具或项目已安装。服务器没有配置对外服务或调度，源码不自动同步 Windows。
