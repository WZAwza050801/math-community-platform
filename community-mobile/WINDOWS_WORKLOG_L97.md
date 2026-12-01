# L97 Flutter / Android 公开附件阅读

日期：2026-11-27；Windows、Flutter 3.50.1 / Dart 3.14.0、Android API 35 只读模拟器；隔离网站与合成 PNG/PDF。未使用真实用户或研究数据。

## 修改

- `app/lib/attachments.dart`、`community_api.dart`、`read_path.dart`：只展示有效的同源附件编号、固定相对路径、PNG/PDF、有效名称与不超过 2 MiB 的公开元数据；点击后重新读取对应讨论及楼层，再下载文件。下载不带账号令牌、不跟随重定向，并检查状态、类型、大小和文件头；失败、撤下、离页和重复点击均有保护。PNG 在 Flutter 内预览，返回讨论后重新读取公开状态。
- `app/android/.../MainActivity.kt`、AndroidManifest 和 `res/xml/public_attachment_paths.xml`：Android 使用非导出的 FileProvider 与仅限 `public-attachments` 缓存目录的 content URI，将公开 PDF 单次授予系统查看器读取。写入在后台线程执行；无查看器时清理并提示，查看器返回后尝试删除临时文件；异常遗留文件超过 24 小时后在下次启动清理。此流程不用于私人附件；外部查看器可能保存或分享公开文件。iOS PDF 暂未实现。
- `app/test/attachment_navigation_test.dart`、`attachment_http_test.dart`：覆盖图片打开与返回、撤下、没有查看器、离页旧响应，以及不安全地址、重定向、类型/大小/文件头和无令牌下载。最初组件测试因功能尚不存在而不能编译，随后修复并通过。
- App、Mac 交接、网站和共用契约 README 更新已实现能力及边界。平台方式参考 [Android FileProvider 官方文档](https://developer.android.com/training/secure-file-sharing/setup-sharing) 和 [Flutter 平台通道文档](https://docs.flutter.dev/platform-integration/platform-channels)。

## 验证

- 根目录 `. .\enter-community-env.ps1`；App 中 `flutter test --no-pub --concurrency=1 --reporter expanded`：160 passed、2 联验 skipped；随后增加一项元数据拒绝用例，附件专项 `flutter test --no-pub --concurrency=1 test/attachment_http_test.dart test/attachment_navigation_test.dart`：6 passed。`flutter analyze --no-pub` 无问题，`pubspec.lock` 未改变。
- `node community-mobile\scripts\joint_acceptance.mjs`：`ok: true`；该脚本核对共享账号、问题、楼层及附件元数据，不替代设备预览。
- Android 35 AVD `app01-poc` 以 `-read-only -no-snapshot -no-window` 运行，使用指向 `10.0.2.2:8998` 的临时包和隔离合成网站：新闻 → 102 第 3 楼 → App 内图片，截图确认图形；返回后定位第 3 楼。系统 PDF 查看器显示合成算式，返回后原讨论可见且应用缓存目录中的临时 PDF 已删除。模拟附件撤下后点击旧入口，出现“附件已撤下或不可用”；仅在该只读模拟器临时停用 PDF 查看器，验证“附件无法打开”提示与临时文件清理，之后已恢复启用。模拟器及隔离网站已停止。
- 最终包 `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功：`app/build/app/outputs/flutter-apk/app-debug.apk` 226512218 字节，SHA-256 `BA5E5482937221C1C5C75FF89FEA8E4A4C0B800B1C71A74E9C3D744A5195AF97`。最终包未装实体机；模拟器另用 8998 临时包。

## 限制和交接

真实 Android 手机、iOS 文件预览与授权、微信 IDE/真机、网页 PDF 视觉、选图上传、私有附件、系统分享策略和真实论坛权限仍未完成或未验。系统查看器可复制公开 PDF，不能将该方法直接用于受限资料；缓存清理失败时系统可能保留临时文件。默认 8000 服务为旧进程，新样例须新版网站和新建演示库。文件逐项同步至独立本地 Git 快照，提交号见车道表；原工程、快照和服务器不自动同步，没有推送或发布。
