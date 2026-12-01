# 数学研究平台开发与环境管理总纲

> 版本 v0.1 · 2026-11-25 · 审议草案 · 维护人：项目负责人  
> 范围覆盖开放问题档案、猜想 Agent、社区网站、微信小程序、iOS／Android App，以及相关设计和服务器运维。

本总纲拟作为项目最高级别的工程管理文件。批准后，项目根目录的 `AGENTS.md` 和各仓库入口应引用本总纲。各子项目的 `README`、开发手册和验收记录负责落实具体操作。`SESSION_LANES.md` 管理本地并行工作与交接。三个独立项目 `ai_math_recommend`、`academic-brief-agent`、`proof-expansion` 可复用机器工具，继续按各自仓库约定管理依赖、发布与数据。

2026-11-25 环境整理：C 盘已建立 Flutter 3.50.1 和 Node 22.23.2 的共享副本，项目 PowerShell 会话可执行 `. .\enter-community-env.ps1` 选择它们。原 D 盘工具暂时保留以兼容现有调用。社区网站已声明 Python 3.12，本地 Git 基线与 Windows 干净检出验收记录见 `ENVIRONMENT_STATUS.md`。

2026-11-25 服务器环境：Termius 连接的是 Linux 服务器 `node01`，本机 SSH 别名同为 `node01`。数学平台工作区已建立在 `/home/user/Wholeworks/wanganan/math-research-platform/`。其 `source/` 为社区本地基线 `20d8b54` 的独立检出，`runs/`、`data/`、`backups/` 为该工作区预留目录。服务端使用系统 Python 3.12.3、用户级共享 uv 和现有 Node 22，执行 `. /home/user/Wholeworks/wanganan/math-research-platform/env.sh` 选择工具，网站依赖在自己的 `.venv`。服务端网站 29 项测试、小程序逻辑 9 项测试及健康检查通过，小程序测试结束需人工清理临时网站进程。该工作区当前用于开发、测试及未来服务准备，未部署服务或设置定时任务；源码不会与 Windows 自动同步。

当前 Windows 原工程在 `D:\数学研究平台开发\community-web`、`community-mobile`、`open_problem_db` 和 `community-design`。`community-local-baseline` 是独立的 Git 快照。Mac 尚未连接或验证实际文件，iOS 的环境要求和步骤以 `community-mobile/app/MAC_HANDOFF.md` 为交接入口。服务器现有 `math_openproblem/` 存放历史数据库及管线，`pengzhuang/`、`pengzhuang-dev-env-20261125/`、`pengzhuang-qa04-2p/` 属于碰撞全明星，均有各自的工作与运行状态。

项目负责人决定主开发平台、环境基线、仓库及数据的访问范围。平台负责人维护本平台的启动与验收记录。调整平台分工、工具基线或共享范围时，在本总纲记录日期和决策，并同步受影响的手册。

## 1. Windows、Mac 与服务器分工

| 工作 | 主环境 | 验收归属 |
| --- | --- | --- |
| 社区网站、后端、共用数据契约和设计 | **Windows** | Windows 跑网站测试及浏览器演示。涉及跨平台启动、文件路径或脚本的变更，由 Mac 补跑对应流程。 |
| 开放问题档案、猜想 Agent 的日常开发 | **Windows** | 本地用固定样例或只读快照验证。依赖 Bash、cron、服务器路径或资源调度的改动在 Linux 同类环境验证。 |
| 微信小程序 | **Windows** | Node 测试在本机跑，开发者工具编译、微信分享、登录、HTTPS 与体验版在配置齐备后用微信真机验收。 |
| Flutter 共用 Dart 代码与 Android | **Windows** | 共用层跑 Flutter 测试。Android 构建并在 Android 真机核对启动、联网、登录和关键阅读路径。 |
| iOS 原生工程、模拟器、签名、真机、TestFlight | **Mac** | 在装有 Xcode 的 Mac 上分别记录模拟器、真机、签名和 TestFlight 的实际结果。Mac 可从同一源码启动本地网站与 Flutter，用于 iOS 联调。 |
| 正式研究库、定时任务、批量计算与服务器部署 | **Linux 服务器** | 在服务器或等价的 Linux 测试环境核验服务、权限、调度与恢复。正式研究库的写入按现有备份、副本预演、单写者流程执行。 |

Windows 和 Mac 从同一 Git 提交恢复共享代码与契约。需要平台独有工具的任务进入相应平台的待验收清单，共用代码可继续推进。Windows 上的 Flutter 测试和 Android APK 分别记为共用层测试和构建证据，iOS 结果由 Mac 的实测记录给出。

## 2. 工具与项目环境的摆放规则

| 层级 | 管理方式 |
| --- | --- |
| **机器工具** | Windows 上新安装或计划迁移的便携工具优先放在 `C:\DevToolchain`，系统安装器、Android SDK、uv 管理的 Python 等可留在各自的 C 盘标准位置。每台机器维护自己的 PATH 和 SDK 路径。Mac 用本机的安装方式维护相应版本。 |
| **项目配置** | D 盘项目保存源码、依赖声明、锁文件、运行时版本要求、无密钥的配置模板和启动说明。共享配置优先使用相对路径、PATH 上的命令或环境变量，机器专属路径由本机配置提供。 |
| **隔离环境与缓存** | 网站按项目用 uv 创建 `.venv`，可留在工作区内，通过共享 Python 和 uv 缓存恢复。Flutter SDK、Dart 包缓存、Android SDK 和 Gradle 下载由本机复用。各平台按锁文件恢复本机依赖，环境目录和缓存由工具重新生成。首次恢复可能下载项目依赖，之后复用本机缓存。 |
| **凭据与数据** | 真实 `.env`、API 密钥、SSH 密钥、签名材料及敏感数据各自存入获准的本机或服务器位置。Git 记录配置所需的变量名、示例和操作说明，备份位置与恢复责任单独登记。 |

同一台机器同一用途优先复用已安装且版本匹配的工具。新工作区先检测版本，再恢复项目依赖。新版本确有必要时与原工具并存，并在项目基线中明确选择。变更 PATH、升级或迁移共享工具之前，先确认其他项目的使用情况。现有 Flutter 与 Node 继续按当前路径复用。计划迁移时，先在 C 盘切换同版本并验证项目，再退役旧路径。

## 3. 当前环境台账与拟定基线

| 项目 | 2026-11-25 Windows 现状 | 草案基线 |
| --- | --- | --- |
| Git | `C:\DevToolchain\Git\bin\git.exe`，2.45.0 | 用 PATH 中的机器级 Git，记录验收所用版本。 |
| 网站 Python / uv | uv 0.10.12，位于 C 盘用户目录。网站 `.venv` 使用 uv 管理的 CPython **3.12.13**，禁用系统包。`C:\Python313` 的 Python 3.13.1 也在 PATH。 | 网站以 **Python 3.12** 为跨端基线，补版本声明并保留 `pyproject.toml`、`uv.lock`。其余研究项目按自身依赖选择 Python。 |
| 研究库 / 猜想 Agent | 猜想 Agent 默认模式声明 Python 3.10+、使用标准库。研究库中另有批处理和服务器脚本。 | 按实际使用的管线补依赖与运行说明，先记录已验的范围。可选 Lean 工具链按研究任务标注版本。 |
| Node.js / 小程序逻辑测试 | Node **22.23.2** 已建立 `C:\DevToolchain\Node22` 共享副本，旧版仍在 D 盘；项目入口可切换当前 PowerShell 会话。 | 小程序逻辑测试采用 **Node 22**。微信开发者工具版本和小程序基础库版本以首轮工具验收为基线。 |
| Flutter / Dart | `C:\DevToolchain\Flutter` 为 Flutter **3.50.1 stable**、Dart **3.14.0**；D 盘旧副本保留。项目入口配置当前 PowerShell 会话的 PATH。App 有 `pubspec.lock`。 | Windows 与 Mac 先对齐 Flutter **3.50.1 stable**，使用 SDK 配套 Dart。 |
| Android SDK / JDK | SDK 在 `%LOCALAPPDATA%\Android\Sdk`，已有 API 35、36 和对应构建工具。PATH 可见 JDK 21。App 已有 debug APK 的构建记录。 | 复用 SDK、JDK 和 Gradle Wrapper，首次真机回执记录实际 Gradle JDK、SDK、系统版本。`android/local.properties` 由各机生成。 |
| 微信开发者工具 / AppID | 交接记录显示开发者工具安装中止，尚无可用 AppID 和微信真机验收。 | Windows 确认工具安装与测试 AppID 后，从项目目录导入并记录编译及体验验证。 |
| Mac / Xcode | 已有 Mac 交接说明。待登记 Mac 型号、macOS、Xcode 和实际 iOS 验收。 | 依 Mac 实测确定 Xcode、模拟器及签名环境版本，从同一提交恢复网站和 App。 |

机器路径是盘点记录。项目启动命令、README 和脚本使用平台通用入口。现有 Android 构建曾因中文工作区启用 `android.overridePathCheck=true`，这个项目的路径兼容性按实际构建回执判断。

## 4. 新工作区的恢复与交接

1. **拿到同一份代码。** 从对应 Git 仓库检出指定提交，读项目入口、版本声明和无密钥的配置说明。配置本机工具路径，并检查 `git --version`、`uv --version`、`node --version`、`flutter --version` 中与任务相关的项。
2. **恢复项目依赖。** 网站在 `community-web` 运行 `uv sync --locked --python 3.12`。App 在 `community-mobile/app` 运行 `flutter pub get`，检查 `pubspec.lock` 有无意外变更。小程序按现有 README 运行 `node --test`。安装或升级工具应对应明确缺项。
3. **跑本机验收。** 网站跑 `uv run --locked pytest -q`，用合成数据启动后检查 `/health/live` 与核心阅读路径。App 跑 `flutter test`，按任务补 Android 构建与真机，或在 Mac 跑 iOS 模拟器与真机。手机联调显式配置可达的 API 地址，Flutter 用 `--dart-define=COMMUNITY_ORIGIN=…`。依赖登录、微信、私有论坛或邮件的用例在对应测试配置就绪后记录。
4. **留下可核对的交接。** 人和 AI 开工都确认工作目录、目标分支、车道、可写范围和目标平台。交接记录包含分支或提交、操作系统、关键工具版本、使用的数据环境、实际通过项、待验证项及接手方式。同一台机器切换工作区时复用工具，跨机器以同一提交和锁文件为准。

## 5. 版本与资产归属

- **开放问题档案**。沿用现有公开代码仓 `math-open-problem-db`。提交前检查文件的公开范围，特别是未提交的研究脚本、证据材料及原文。社区消费经核验并授权的档案导出，保持档案正式库的写入路径独立。
- **社区工程**。建议用一个私有仓库共同管理网站、小程序、App、共享契约和项目自有设计。跨端改动可以在同一提交里检查。当前这些目录还没有远端，先盘出首批收录范围，仓库可见性和协作者由项目负责人确定。
- **研究资产**。正式 SQLite、受限数据、原始论文、运行证据和不可重建的实验结果按各自访问范围备份。登记内容、版本、恢复责任与恢复办法。可重建的缓存、虚拟环境和构建目录从依赖与配置恢复。合成夹具与本项目可公开或可内部共享的配置模板按对应仓库范围纳入版本管理。

## 6. 基线验收与执行顺序

| 顺序 | 交付及验收 |
| --- | --- |
| **1. 保存版本与资产** | 明确社区仓库、可见性和协作范围。审查首批文件后建立可检出的提交。研究库的本地增量按公开代码、内部资料、数据备份分别落实，并验证至少一份重要数据可恢复。 |
| **2. 固定 Windows 入口** | 补齐版本声明、配置模板和启动说明。在另一处干净检出中，复用现有机器工具恢复环境，跑通网站测试、小程序 Node 测试、Flutter 共用测试和 Android debug 构建。 |
| **3. 固定 Mac 入口** | 从同一提交在 Mac 恢复依赖，跑通网站与 Flutter 共用测试，再记录 iOS 模拟器启动和连本地网站的结果。真机、签名、TestFlight 按各自完成情况记录。 |
| **4. 完成平台联调** | Windows 侧补齐微信工具及真机通路、Android 真机，Mac 侧补齐 iOS 真机。在测试环境核对三端能找到同一个账号、问题及楼层。发布排期依据对应平台回执。 |

参考项目记录：[车道与写入范围](SESSION_LANES.md) · [网站入口](community-web/README.md) · [社区跨端验收](community-mobile/ACCEPTANCE.md) · [Mac 交接](community-mobile/app/MAC_HANDOFF.md) · [研究库总纲](open_problem_db/PROJECT_CHARTER.md) · [服务器运维](服务器运维/README.md)

工具文档：[Flutter iOS 环境](https://docs.flutter.dev/platform-integration/ios/setup) · [uv 锁定与同步](https://docs.astral.sh/uv/concepts/projects/sync/)
