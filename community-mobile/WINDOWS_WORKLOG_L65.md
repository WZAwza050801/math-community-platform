# L65 三端讨论正文结构一致性

日期：2026-11-26。Windows、Node 22、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv；隔离 SQLite 和合成内容。

## 修改

- 复现网站把 ` ```tex ` 语言标记与代码分开，而原小程序和 Flutter 将 `tex` 当成代码正文。`miniprogram/utils/read_model.js` 与 `app/lib/read_path.dart` 现在优先使用网站响应的 `blocks`：段落、行内公式、代码块、块级公式及链接地址由同一结构决定，原 `sourceMarkdown` 仍供复制；旧响应缺少结构或含未知类型时回退到原文解析。
- `miniprogram/test/formula_render.test.js`、`app/test/widget_test.dart`：覆盖服务端结构优先、代码、链接地址、公式以及未知类型回退；`scripts/joint_acceptance.mjs`、`app/test/joint_acceptance_test.dart` 扩展同一隔离站点的楼层结构核对；`contracts/README.md` 记录兼容方式。

## 验收

- 加载项目环境后小程序 `node --test`：**98 passed、1 skipped**；`community-mobile/scripts/wechat-local-check.ps1`：16 个 WXML、25 个 JavaScript 检查无错误。
- Flutter `flutter test --concurrency=1`：**62 passed、2 skipped**（联合测试另行运行）；`flutter analyze`：无问题。Android debug 构建成功，正常模拟器 API 地址为 `http://10.0.2.2:8000`；APK 226397754 字节，SHA-256 `B1E4C4F805DE49993B62DC0A7E07AF65BF4118CBE8A6C13C49CF23250AAC8926`。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，网站、小程序模型与 Flutter 从同一 102#3 API 响应读到公式和代码结构；同账号、问题及证据撤回前后状态一致。此测试不代表微信 GUI 或真机视觉一致。
- Android 35 AVD `app01-poc` 以只读、无窗口、不保存快照模式运行，安装指向隔离站点 `10.0.2.2:8998` 的测试构建：从新闻进入 102#3，看到行内公式、矩阵、非法公式原文、金额、代码块和来源地址；模拟器及隔离站点已关闭。测试结束后恢复并核对上述指向 8000 的最终 APK；该最终 APK 未单独安装复验。网站代码未改，完整网站测试沿用 L62 的 98 passed。

## 限制与同步

不同排版器支持的数学命令及具体视觉效果仍需分别核验；移动端正文链接目前以标签和地址显示，没有把它们都变成可点击的站内导航。微信开发者工具当前仍打开另一工程，数学社区 GUI/真机未验；Android 实体机和 iOS 也未验。旧 8000 本地服务未重启。

修改逐项核对后同步独立 `community-local-baseline`，提交号见车道；未推送、发布或修改服务器和正式研究库。
