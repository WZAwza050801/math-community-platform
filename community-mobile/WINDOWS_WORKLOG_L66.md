# L66 移动端讨论正文链接

日期：2026-11-26。Windows、Node 22、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、Android API 35 模拟器；隔离 SQLite 和合成数据。

## 修改

- `miniprogram/utils/content_links.js`、`read_model.js`、`pages/discussion/detail.js`、`detail.wxml`、`app.wxss`：结构化正文中的问题、来源、新闻、讨论楼层提供站内打开入口，保留实际来源楼层的返回上下文。规范 HTTPS 外部地址提供复制按钮；无效或不安全地址不执行。点击前检查当前页面和楼层，迟到的失败回调不覆盖已离开的页面。
- `app/lib/read_path.dart`：Flutter 对同类链接提供打开或复制入口，长标签限制在页面宽度内；复制失败给出提示。目标页通过现有公开读取逻辑重新验证，返回后讨论页重新核查。
- `miniprogram/test/content_links.test.js`、`discussion_problem_navigation.test.js`、`app/test/widget_test.dart`：覆盖不同目标、外部地址、错误地址、复制失败、离页后的旧操作以及来源/原楼撤下；`contracts/README.md` 记录支持范围。

## 验收

- 小程序 `node --test`：**102 passed、1 skipped**。`community-mobile/scripts/wechat-local-check.ps1`：**16 个 WXML、26 个 JavaScript** 检查无错误；微信自带 `wcsc.exe -lc -o NUL app.wxss vendor/math/katex.wxss` 通过。上述检查不代表微信 GUI/真机验收。
- Flutter `flutter test --concurrency=1`：**64 passed、2 skipped**（联合测试单独运行）；`flutter analyze`：无问题。Android debug 构建成功，最终 `app/build/app/outputs/flutter-apk/app-debug.apk` 使用 `http://10.0.2.2:8000`，大小 226400634 字节，SHA-256 `28729768D9A08FC4D45739FAE13C0DA9E7B507CE78816B0969CC4E419861FD27`。
- Android 35 AVD `app01-poc` 以只读、无窗口、不保存快照模式运行，安装指向 `10.0.2.2:8998` 隔离站点的测试构建：从新闻进入 102 第 3 楼，点击正文的“打开：合成讲义”，打开 `source-01`，系统返回后回到第 3 楼；站点日志显示返回时再次读取讨论。临时站点与模拟器已关闭，正常地址的 APK 已恢复并核对哈希；最终 APK 未单独安装复验。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同账号、楼层、问题、来源及证据状态一致。本轮没有改网站源码，完整网站测试沿用 L62 的 98 passed。

## 限制与同步

仅结构化正文中的已支持相对路径可站内打开；其他地址仍显示文本，外部 HTTPS 只复制，不自动打开。微信开发者工具当前是另一工程，数学社区 GUI、字体/公式与链接点击、微信真机仍待验；Android 实体机、iOS 及正式域名跳转仍待验。用户旧版 8000 本地服务未重启。

项目文件逐项核对后同步至独立 `community-local-baseline`，提交号见车道；未推送、发布或修改服务器及正式研究库。
