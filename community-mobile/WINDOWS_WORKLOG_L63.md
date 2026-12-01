# L63 Flutter 数学阅读排版

日期：2026-11-26。Windows、Flutter 3.50.1 / Dart 3.14.0、Node 22、Python 3.12 / uv、Android API 35 模拟器；只使用隔离 SQLite 和合成内容。

## 修改

- `community-mobile/app/pubspec.yaml`、`pubspec.lock`：添加 `flutter_math_fork` 0.7.4（Apache-2.0），锁定新增传递依赖；已有依赖版本和项目的 pub 镜像来源保持不变。
- `community-mobile/app/lib/read_path.dart`：讨论正文的 `\(…\)` 与 `$$…$$` 分别排版为行内和块级公式，宽公式在自身区域横向滚动；点击公式可打开可选择的源码。对 1 万字符以上及解析失败的公式保留原文。行内代码中的分隔符、代码块和金额保持字面显示，显示使用提示。解析使用独立宏和 1000 次展开上限。
- `community-mobile/app/test/widget_test.dart`：覆盖行内/块级渲染、源码弹窗、非法命令回退、公式区域宽度、代码分隔符及原阅读链；`app/README.md`、`app/MAC_HANDOFF.md` 更新依赖和 Mac 验收边界。

## 验收

- 设置 `PUB_HOSTED_URL=https://pub.flutter-io.cn`，运行 `flutter pub get --enforce-lockfile`：成功，锁文件哈希未变化。
- `flutter test --concurrency=1`：**60 passed、2 skipped**（联合测试另行运行）；`flutter analyze`：无问题。新增测试先确认原版没有实际排版，再验证渲染、源码与失败回退。
- Android API 35 AVD `app01-poc` 以 `-read-only -no-window -no-snapshot-save` 启动，使用临时测试 APK 和独立站点 `10.0.2.2:8998`：新闻进入讨论 102 第 3 楼，实际看到行内求和与矩阵；点按行内公式出现可选择源码的对话框，非法公式显示原文。模拟器和隔离服务均已关闭。截图临时位于系统临时目录 `math-flutter-l63.png`。这不是实体机或 iOS 验收。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，网页、小程序逻辑和 Flutter 的同账号、讨论、问题及依据撤回状态一致。网站与小程序源码未改，其完整测试沿用 L62 / L61。
- `flutter build apk --debug --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；最终 `app/build/app/outputs/flutter-apk/app-debug.apk` 为 226399737 字节，SHA-256 `EB665A3B3E2DCAA4F27F2A550CA2DDC277F4CC09615198DB806AE5B81C4900AB`。它与上述指向 8998 的模拟器测试构建仅使用不同的测试地址；该最终 APK 尚未重新安装到模拟器或实体设备。

## 限制与同步

`flutter_math_fork` 的公式命令支持范围与网页 KaTeX 有差异，不能把模拟器可显示的样例当成所有 LaTeX 均兼容；当前组件未提供网页 KaTeX 等价的统一尺寸上限，复杂或极端输入仍需后续评估。小程序仍显示源码，实体 Android、iOS、VoiceOver、实际选择复制及附件须各自实测。用户旧版 8000 演示服务未重启。

相关文件逐项核对后同步到独立 `community-local-baseline`，提交号见车道；不推送、不发布、不修改服务器和正式研究库。
