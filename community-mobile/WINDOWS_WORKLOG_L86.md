# L86 从本地快照干净恢复

日期：2026-11-27，Windows；从独立本地 Git 快照的提交 `6cc50f2738db4ea8507175d53181796d91ed30a2` 克隆至系统临时目录 `C:\Users\31168\AppData\Local\Temp\math-community-l86-e6728b9155c0`。使用合成数据，没有操作正在运行的网站数据库、其他微信项目或服务器。

## 恢复与验收

在隔离克隆的根目录执行 `. .\enter-community-env.ps1`：

- 网站目录 `uv sync --locked --python 3.12` 恢复 Python 3.12.13 环境；`uv run --locked pytest -q`：118 passed，1 条既有 Starlette 弃用警告。
- 小程序目录 `node --test --test-reporter=spec`：194 passed、1 skipped；`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、27 JavaScript，错误 0。后者不是微信开发者工具的完整工程编译。
- Flutter 目录设置项目 README 所列镜像后 `flutter pub get --enforce-lockfile`，再执行 `flutter test --concurrency=1 --reporter expanded`：122 passed、2 skipped。两个跳过项随后由联合验收实际运行。
- Android 目录设置 `ANDROID_HOME` 及项目 README 所列镜像后执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle`：BUILD SUCCESSFUL。隔离 APK 为 163,749,907 字节，SHA-256 `4828F852609F797358CF226AEECE896BFEBC3A755AFAC226F155511B16E620A2`；构建有现存 Gradle、Android 插件与依赖弃用警告。此包使用默认 `127.0.0.1:8000`，不直接指向 Android 模拟器宿主机；设备联调须按 App README 配置 origin 重新构建。未安装这个包，`adb devices` 没有列出设备。
- 根目录运行 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`；隔离站核对相同账号 user-a、讨论 102 第 3 楼、问题 Q-A、来源 source-01、两端投稿及证据核验/撤回，两个 Flutter 联验用例通过。
- 恢复、测试和构建后两个锁文件未变化，隔离检出的 Git 工作区无跟踪文件修改。

## 原工程与快照差异

对快照中网站、移动端、设计及公开试样已跟踪文件逐一计算 SHA-256：459 个对应文件中 458 个字节相同，1 个不同；无对应文件缺失。差异是原工程 `community-mobile/miniprogram/project.config.json` 的 `setting.minifyWXML` 为 `true`，快照中未显式设置该项。本检查不覆盖未跟踪文件。微信开发者工具的实际效果尚未验证，因此保留原配置，不擅自覆盖或同步此差异。

## 限制与交接

本次验证的是 `6cc50f2` 的干净检出及对应锁文件；临时目录只是验收产物，可能被系统清理，APK 不纳入 Git。微信开发者工具完整编译和模拟器互动、微信真机及真实账号、Android 实体机、Mac/iOS 与真实论坛仍需对应环境。未推送、未发布；服务器检出与本地快照、原工程都不会自动同步。

本日志需同步到独立本地 Git 快照；新增日志提交号记在根目录 `SESSION_LANES.md`，不改变上述被验收的源码提交。
