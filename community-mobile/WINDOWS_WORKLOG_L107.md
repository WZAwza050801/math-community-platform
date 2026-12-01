# L107 Android 图片引用回复

日期：2026-11-27。Windows、Flutter 3.50.1/Dart 3.14、Node 22、Python 3.12 与项目锁文件；仅隔离 SQLite、合成账号和图片。

## 实现

- Android `MainActivity.kt` 通过系统 `ACTION_OPEN_DOCUMENT` 选择单张 PNG，仅读取选中的 `content:` URI，不申请宽泛存储权限；后台读取上限 2 MB，检查文件头，取消保留原草稿。
- `community_api.dart` 提供受限制的图片暂存、删除和引用回复的附件标识；上传禁止重定向、限制响应大小，按当前会话发送 Bearer，不因旧请求 401 清除新账号。网站进一步校验 PNG、尺寸、审核和公开权限。
- `read_path.dart` 选图、上传、重试、移除并随引用提交。上传结果不确定时当前页面用同一图片和标识重试；选图或请求迟到时检查账号、服务、楼层和页面。`reply_draft_store.dart` 兼容旧五字段草稿，并按账号、服务和楼层保存已确认图片标识；带图回复结果不确定时先查原请求再重试。用户确认继续编辑时先说明原图片需重选，保留正文且不自动提交。
- 当前只用于网站 `SITE_ENV=dev/test` 的本机演示，只支持 Android 的一张 PNG 引用回复；证明/新问题、微信、iOS、正式存储和 PDF 上传尚未接入。未确认的图片字节只在当前页面内存；离开后需重新选择，服务端可能留有暂存直到过期或清理。

## 实测与命令

- 根目录加载 `. .\enter-community-env.ps1`。`flutter test test/image_upload_test.dart test/reply_draft_store_test.dart --concurrency=1 --reporter expanded`：10 passed；回复界面专项覆盖取消、暂存恢复、未知结果同标识重试、移除、账号切换、待确认后继续编辑。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`；Flutter 实际上传合成 PNG、引用 102#3、重复请求只产生同一楼层，网站和小程序模型读到 Flutter 新发表的 102#13。
- 独立、只读覆盖层的 Android API 35 x86_64 AVD；用 `adb reverse tcp:8000 tcp:18947` 连接本机临时网站与独立 SQLite，安装本轮 debug APK，登录合成账号。从系统 Downloads 选取 853 字节的合成 PNG 并发表引用，模拟器显示“回复已发布：第 12 楼”；网站实际读取 102#12 和一张 `image/png`。系统选图取消后保留正文；选择 2,097,153 字节合成文件时显示“图片超过 2 MB”且正文保留。测试完停止本轮模拟器和临时站点；不等于实体机验收。
- `flutter test --concurrency=1 --reporter expanded`：186 passed、2 项跨端联验跳过，这两项由上述联合验收执行；随后新增的会话失效与重定向专项测试通过。首次全量运行中两项回复草稿测试因新旧测试共用地址而超时；隔离测试地址后，相关文件 11 项及全量重跑通过。`flutter analyze` 无问题，`flutter build apk --debug` 成功；最终 APK SHA-256 `f576855780eb61b745d6d4024c2c949a484a741905e819e215c2209215305ef9`。上述 AVD 操作使用补充待确认图片提示前的构建，最终包尚未在模拟器或实体机安装。

## 限制与交接

无 Android 实体设备；微信 GUI、微信真机、iOS/Mac、真实身份和论坛、正式附件存储仍待各自环境与政策。系统选择器方案参考 [Android 文件选择器说明](https://developer.android.com/training/data-storage/shared/documents-files) 与 [Intent 文档](https://developer.android.com/reference/android/content/Intent#ACTION_OPEN_DOCUMENT)。项目文件与本记录需同步独立 `community-local-baseline` 并逐项校验；服务器检出不自动同步，不推送或发布。
