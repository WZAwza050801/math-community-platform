# L35 Flutter 举报表单

日期：2026-11-26。环境：Windows、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv；使用合成数据和隔离服务。

## 实现

- 修复点击“举报”立即发送固定示例说明的问题。现在弹出表单，由用户选择辱骂、垃圾信息或未核实的批量内容，并填写说明；空白不能提交。举报只进入站务队列，不自动改变风评。
- 表单绑定发起时的账号、会话和独立请求标识；发送中禁用重复点击。响应不明时锁定原内容，在同一表单内重试复用原请求及标识，由后端幂等规则避免重复记录。
- 修改 `community-mobile/app/lib/read_path.dart`、`community-mobile/app/test/widget_test.dart`、本工作记录与根目录车道表 L35 行。

## 验收

- 根目录 `. .\enter-community-env.ps1` 后，在 `community-mobile/app` 执行 `flutter test --concurrency=1`：**25 passed、1 skipped**。跳过项为联合服务脚本独立执行的用例；L33 跨端联合脚本通过。
- `flutter analyze`：`No issues found!`。组件测试确认打开表单不发送、缺字段被拒、所选规则与用户说明进入请求、响应丢失后同一表单重试的请求完全相同。
- 按 README 设置 Flutter/Pub 镜像，在 `app/android` 执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle "-Pdart-defines=Q09NTVVOSVRZX09SSUdJTj1odHRwOi8vMTAuMC4yLjI6ODAwMA=="`：**BUILD SUCCESSFUL**；APK 182,625,926 字节，SHA-256 `1A6FE13CDB060D0752F4A1EBBD1CBC3EB461E68F233B21C31EFECDB954E43127`，地址为 `http://10.0.2.2:8000`。保留既有 Gradle/AGP 弃用提示。
- 本轮没有在 AVD 或实体设备操作新表单。举报待确认状态目前只保存在打开的表单内；关闭表单或系统终止后无法用旧标识确认结果，重新提交可能形成另一条举报，需后续增加跨会话恢复或查询能力。

## 同步

两项代码/测试文件及本记录逐项哈希核对后同步至独立本地 Git 快照，提交号见 L35 车道；仅本地提交，未改锁文件或服务器检出。
