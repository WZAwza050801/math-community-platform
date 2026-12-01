# L18 Windows 工作记录：Android D03 与 Flutter 阅读链 AVD 验收

日期：2026-11-26。车道：L18。运行环境：Windows 11、Flutter 3.50.1 / Dart 3.14.0、Android 35 AVD `app01-poc`。本项只做合成数据运行验收，没有修改 Flutter 业务源码。

## 被验版本

- APK：`community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`
- 大小：182,582,994 字节
- SHA-256：`3B60954A2A3471BF34D5B91B14737ABEAD8A5E05BA5EE642C82CD0792C41FE3D`
- 构建的 `COMMUNITY_ORIGIN` 为 `http://10.0.2.2:8000`；宿主网站只监听本机 `127.0.0.1:8000`，提供合成演示数据。

## 操作与实际结果

- 用 `adb install -r` 安装 APK，再通过 `monkey` 启动 `edu.example.mathcommunity.community_app`，启动成功。UIAutomator 读到“已与网站首页对齐”、合成新闻、十大热帖和四个导航入口。
- D03 返回键/IME：在首页搜索页聚焦输入框，`dumpsys input_method` 显示 `mInputShown=true`；第一次 `adb shell input keyevent 4` 后变为 `false`，搜索页仍在；第二次返回后搜索页关闭并回到首页。证明系统返回先收软键盘，再退页面。
- 当前 APK 阅读链：新闻“学院简讯：数论讨论进入第三楼” → 讨论 102#3 → Q-A → `source-01`。Q-A 页面显示“当前状态待核验”，同时列出总体证据与特例/撤回时间线。来源页返回 Q-A 后，点“返回讨论 102 第 3 楼”，UIAutomator 再次读到第 3 楼和关联 Q-A；原楼没有被替换成题目或来源页。
- 102#3 的长块公式可在局部容器中横滚；UIAutomator bounds 为 `[42,1884][1017,2042]`，视口宽 975 px，小于 1080 px 屏幕宽。金额 `$100`、代码标记与正文仍保留原样。
- 搜索空结果、撤下内容、缺失楼层、引用/举报禁用、提交幂等另有 Flutter widget/API 测试覆盖；本 AVD 轮次没有构造这些服务器状态。
- AVD 验收后执行 `adb -s emulator-5554 emu kill`；当前无实体 Android 设备，AVD 结果不代表厂商真机、TalkBack 或预测性返回验证。

## 可复跑步骤

1. 项目根目录执行 `. .\enter-community-env.ps1`，启动 `community-web` 的合成站点于 `127.0.0.1:8000`。
2. 在 `community-mobile/app/android` 按 `community-mobile/WINDOWS_WORKLOG_L17.md` 中已记录的 Gradle 镜像命令构建 debug APK，确保 define 使用 `http://10.0.2.2:8000`。
3. 启动 API 35 AVD `app01-poc`，`adb install -r` 安装该 APK 并用 `monkey` 启动包名 `edu.example.mathcommunity.community_app`。
4. 用 UIAutomator 获取搜索输入框 bounds；聚焦后用 `dumpsys input_method` 核对 IME 可见，依次发送两次 `KEYCODE_BACK` 并分别核对搜索页/首页。再按新闻、讨论、问题、来源入口复走阅读链。

## 限制

- 本回执验证的是虚拟 Android API 35 环境。实体手机、不同厂商键盘与导航方式、TalkBack、进程回收、App Links 签名和真实账户仍需各自条件。
- 源码与 `community-local-baseline` 是独立目录；本记录和验收页已明确同步并作本地 Git 提交，未推送，服务器检出未改。