# L40 举报异常记录恢复

日期：2026-11-26。Windows；Flutter 3.50.1 / Dart 3.14.0、Node 22.23.2、Android 35 AVD `app01-poc`。仅使用隔离合成数据。

## 实现

- 小程序与 Flutter 在举报待确认或本机记录损坏时提供“清除本机记录”；用户确认前说明清除无法撤回可能已受理的举报，重新提交可能重复。取消不会删除；清除后重置表单，不自动重发。
- 小程序校验保存记录字段，通过存储键列表区分缺失键和空值记录；异常记录阻止提交。确认期间校验账号、会话、服务地址和原记录是否变化；切换服务后旧响应不能进入新服务页面。Flutter 对文件内容计算指纹，并在当前应用进程内串行处理同一记录的读取、保存和清除；确认时只删除未变化的记录。文件损坏时可通过相同确认流程清除；一般存储读取失败不提供删除，避免误删未知内容。
- 修改 `community-mobile/miniprogram/pages/report/index.js`、`index.wxml`、`miniprogram/test/report_recovery.test.js`、`app/lib/report_store.dart`、`app/lib/read_path.dart`、`app/test/report_store_test.dart`、`app/test/widget_test.dart`、本记录与根目录 L40 车道。

## 验收

- 根目录加载 `. .\enter-community-env.ps1`；小程序目录 `node --test`：**51 passed、1 skipped**。小程序目录外调用 `community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、21 个 JavaScript 检查无错误；不是微信 GUI 完整编译或真机验收。
- App 设置 README 的 Flutter/Pub 镜像后 `flutter analyze` 无问题，`flutter test --concurrency=1` **34 passed、1 skipped**（跳过项由联合脚本独立执行）。此后补充“恢复被 422 拒绝”断言，单独执行对应 Flutter 组件测试通过；小程序完整测试包含同类场景。覆盖取消、明确确认、损坏记录、服务/账号变更、确认期间记录变化、恢复遭拒绝及不自动再次发送。
- `app/android` 运行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**，保留原有 Gradle 提示。APK 196,951,826 字节，SHA-256 `13D4B6927C25F15CA61DF9AEE0EF022E56266B6B9E4D178D08579F277C7ADC20`，目标为模拟器宿主机 `http://10.0.2.2:8000`。
- Android 35 AVD 安装新版，以合成账号登录并到 `102#3`；在本次专用模拟器的应用私有目录中创建一份空的合成损坏记录，界面显示记录损坏且提交禁用。打开确认对话框显示重复举报提示；点取消后文件仍存在，再确认清除后文件消失，表单重新启用。测试期间未发送举报；AVD 与专用隔离网站已停止。
- Flutter 同一记录的串行锁仅作用于当前 Dart 进程；未验证多个独立进程同时访问同一文件。实体 Android、iOS 和微信开发者工具中的新界面仍待实测。小程序 GUI 尚未实测系统存储接口和清除确认。

## 同步

上述代码、测试及本记录逐项同步到独立 `community-local-baseline` 并核对哈希，提交号见根目录 L40 车道。未推送、未改服务器检出或正式研究库。
