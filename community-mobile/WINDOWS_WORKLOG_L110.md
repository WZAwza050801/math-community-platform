# L110 Android 模拟器演示连接与构建说明

2026-11-27，Windows，Flutter 3.50.1 / Dart 3.14、项目 `pubspec.lock`，Android API 35 `app01-poc` 只读覆盖层。网站为已有本机 127.0.0.1:8000 合成演示服务，仅执行公开读取；未修改用户数据或部署服务。

## 问题与变更

`lib/main.dart` 在未指定 `COMMUNITY_ORIGIN` 时默认 `http://127.0.0.1:8000`。Android 的 127.0.0.1 指设备自身；上一轮 `flutter build apk --debug` 没有指定地址，而 README 却说当前包配置了模拟器宿主机地址。修正 `app/README.md`：明确未指定时的真实默认值，将模拟器构建命令显式指定 `http://10.0.2.2:8000`，并区分真机局域网地址与默认演示站仅监听回环的限制。未改变 Dart 代码或设备安全配置。

## 实测

- 根目录 `. .\enter-community-env.ps1`；在 `community-mobile/app` 运行 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000`：成功，生成 `build/app/outputs/flutter-apk/app-debug.apk`，226,531,931 字节，SHA-256 `8E01B061759877F3A16ACDB4DBE518525DE38823CF3E782187189380BB754622`。APK 是构建产物，不纳入源码快照；未来重建可能覆盖。
- `app01-poc -read-only -no-snapshot -no-window -no-audio -port 5580`，通过 `adb -s emulator-5580` 安装以上实际 APK 并启动；`adb reverse --list` 为空。界面显示“已与网站首页对齐”、合成新闻及热帖；点击第一热帖进入同一讨论，界面显示 Q-A 及第 1、3 楼。只读模拟器已停止，不等于 Android 实体机验收。
- 原工程及本地快照的 `pubspec.lock` SHA-256 均为 `0E3059E24CC7DE18D8AA5BDA28A80F0232316DA2F3657A126AEE30ABB4F65483`。本轮只改说明和构建参数，没有改 Flutter 代码；Flutter 全量测试沿用 L107 的 186 passed/2 联验执行及后增专项，不冒称本轮重跑。

## 交接与限制

使用该 APK 时，先运行 `community-web/start-demo.cmd` 并保持窗口打开，再在 Android 模拟器安装 APK；默认构建产物可能被后续构建覆盖。实体手机访问需要可达的局域网监听、设备地址和适当的网络配置，尚未验收；正式环境需单独设计 HTTPS 与身份接入。iOS 需 Mac。原工程与独立 `community-local-baseline` 不自动同步，本轮 README 与记录需单独复制校验，服务器检出不自动更新。
