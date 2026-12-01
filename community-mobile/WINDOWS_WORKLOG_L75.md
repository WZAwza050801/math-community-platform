# L75 Flutter 回复跨页面与本机恢复

日期：2026-11-27；Windows、Flutter 3.50.1、Dart 3.14.0、Node 22、Python 3.12，合成账号和隔离 SQLite。没有访问正式研究库或发布。

## 修改

- `app/lib/reply_draft_store.dart`：应用专用目录中按服务和账号散列分目录、按讨论及楼层分文件保存回复正文、引用、请求标识和状态；不保存令牌。同一 Dart isolate 内操作按账号排队，以内容指纹比较版本，阻止旧页面覆盖新记录；损坏记录保留并支持确认清除。新版本先写临时文件并 flush，再重命名成独立版本，提交后尽力清理旧版本。
- `app/lib/{main,community_api,read_path}.dart`：正式 App 入口启用存储；讨论页读取和自动保存对应草稿。发送前必须成功持久化待确认标识，恢复时先查回执，保存失败阻止发送。保存进行中阻止返回，保存失败后离开需确认；注销成功后尝试清除当前服务及账号全部回复，失败会提示。旧版来源不明的恢复仍需确认，旧请求结果不能覆盖其他账号。
- `app/test/reply_draft_store_test.dart`、`app/test/reply_navigation_test.dart`：覆盖真实导航返回、跨账号隔离、结果不明不重复提交、保存失败和返回保护、App 销毁后新实例恢复、账号注销清理范围，以及存储队列、冲突、损坏和清除。更新 `app/README.md`、`app/MAC_HANDOFF.md`。

## 验收

- 跨页面测试先在 L74 版本复现重新进入讨论后草稿丢失，本轮实现后通过。
- 根目录 `. .\enter-community-env.ps1` 后，在 `app` 运行 `flutter test --no-pub --concurrency=1`：**85 passed、2 skipped**，两项跨端用例由联合脚本单独运行。`flutter analyze --no-pub`：无问题。
- `node community-mobile\scripts\joint_acceptance.mjs`：两项 Flutter 联验通过，输出 `ok: true`；同一隔离数据库核对账号、问题、楼层和来源。本轮回复返回与磁盘失败由上述页面和存储测试覆盖，不由联合脚本推断。
- Android API 35 AVD `app01-poc` 以只读、无窗口、不保存快照模式启动；中间 APK 指向独立合成站点 `10.0.2.2:8998`。实际登录合成账号，从新闻进入讨论 102 的第 3 楼，填写 `L75-AVD-draft`，返回后重新进入仍可见；强制停止 App、重新启动并登录同一账号后再次进入，正文仍为 `L75-AVD-draft`。保存尚在进行时，返回动作提示等待。该演练未发表回复；隔离站点、模拟器与临时数据库已关闭或清理。
- 最终运行 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功，输出 `app/build/app/outputs/flutter-apk/app-debug.apk`，大小 226448216 字节，SHA-256 `71A000B819506F165E3B932457476E111B5B286F74732E2DBF75C06BB5D9464C`。最终包与 AVD 中间包源码相同、接口地址不同；最终包未另行安装。

## 限制与交接

回复记录仅保证同一 Dart isolate 中的操作顺序；无跨进程锁、目录 fsync 或断电原子性保证，异常中断可能留下旧版本文件；数据未额外加密，卸载、清除数据、换设备和设备损坏可能丢失。账号清理若遇文件系统异常可能部分完成并提示。Android 实体机、Mac/iOS、真实账号和微信开发者工具尚未验收。

证明和退回修订仍使用 Flutter 页面状态恢复；切换底部栏目或页面销毁后的保留需要单独以实际导航核实，不能由本轮回复验收推断。原 8000 演示站和其他微信项目未重启或切换。

本轮文件须逐项同步至独立 `community-local-baseline` 并本地提交；它与原工程及服务器检出不会自动同步，未推送或发布。
