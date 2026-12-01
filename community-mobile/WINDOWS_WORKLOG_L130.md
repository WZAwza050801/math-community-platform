# L130 当前演示跨端阅读走查

2026-11-27，Windows、Node 22.23.2、微信开发者工具 Nightly 2.01.2601082 游客模式、Android API 35 只读 AVD；均连接本机 8999 合成演示站。没有上传或发布、没有更改服务器及正式研究库。

## 走查与实际结果

- 微信：先检查游客开发版、新闻首页、8999 和没有其他 `community.*` 缓存。通过 CDP 调用小程序实际页面方法，从 `news-demo-01` 打开新闻详情，读到讨论 102 第 3 楼和 Q-A；进入 102#3，打开 Q-A、source-01，再由来源页返回 102#3。问题与来源页面的实际 DOM 分别包含 Q-A、“待核验”和 source-01 等文字。脚本调用页面方法，并非逐项人工点击；未登录或发表，未清除社区缓存。结束后保留在 102 第 3 楼，新闻和新闻详情在返回栈中。
- 第一次自动化在等待讨论页面约 10 秒后超时；重试和一次直接导航调用也未在短时限内确认。稍后实际观察到两个重复的 102#3 页面与其渲染内容，完成后按当前页面状态回退一次，堆栈恢复为首页 → 新闻详情 → 讨论。同期 Android 模拟器正在运行；是否与系统负载有关没有确认，不能把超时直接认定为页面缺陷或忽略它。
- Android：设备列表原为空，以 `emulator.exe -avd app01-poc -read-only -no-snapshot-save -no-window -no-boot-anim -no-audio -gpu swiftshader_indirect -port 5558` 启动临时只读模拟器。`adb -s emulator-5558 install -r community-mobile/app/build/app/outputs/flutter-apk/app-demo-8999-debug.apk` 成功，`adb -s emulator-5558 shell am start -n edu.example.mathcommunity.community_app/.MainActivity` 成功。APK SHA-256 为 L128 的 `A6100D7DB0F2DEF09A905E63A078C91531073D8A03B98E923C60F114743CD238`。
- 在模拟器界面实际点选新闻 → 讨论第 3 楼 → 相关问题 Q-A → 合成讲义 source-01，再返回问题、返回 102#3。问题页面显示“当前状态待核验”，特例事件有独立范围和核验状态；未将特例当成原题解决。查看模拟器连接时，`/proc/net/tcp` 可见到 8999 的连接，未见到 8998/8000 的连接。
- 在该只读模拟器以页面中显示的 `lin.an@campus.example` 合成账号登录，看到本人发表列表；点击“退出这一台设备”后，页面显示退出提示及登录提示。没有发表、举报或更改研究数据；会话由本机服务处理。按进程命令行和 AVD 名核对后关闭本轮只读模拟器，`adb devices -l` 为空。此项不代表 Android 实体机验收。

## 环境与验证

- 工作区根目录执行 `. .\enter-community-env.ps1`。微信通过现有 19222 调试端口调用页面方法并读取页面状态/DOM；截图请求曾超时，最终证据使用 DOM 和应用状态，没有把截图超时说成页面错误。
- Android 用 `adb ... shell uiautomator dump /sdcard/l130-ui.xml` 读取只读模拟器可访问性文本与坐标，真实发送 `input tap` 和系统返回；临时设备叠加层随模拟器关闭。没有读取其他应用的数据。
- 本轮只修改本记录及小程序、App README，未修改业务源码或重新运行全量测试。最近网站 216 passed、跨端联合验收见 L127，小程序 303 passed / 1 skipped 及微信编译日志见 L129，Flutter 201 passed / 2 联验另跑和 Android 构建见 L126/L128。

## 交接

本记录和两个 README 同步至独立 `community-local-baseline` 并本地提交；提交号见根目录车道和进度表。8999 演示服务继续运行，原演示站与数据库未改动；服务器检出不会自动同步。完整人工微信旅程、微信 SDK 统计连接、微信和 Android 实体机、真实身份/论坛及 Mac/iOS 仍待各自验收。
