# v6 跨端阅读隔离核验（L184-GK）

使用 v6 冻结站点代码和新建合成 SQLite，以 FastAPI TestClient 实际调用讨论及附件 API；小程序运行现有 Node 读取模型，App 仅把暂停的原工程 `lib`、`assets` 和锁文件复制到独立目录运行 Flutter 组件测试。没有修改原移动端工程、活动演示内容或编辑器。合成楼层包含中文、行内与块级公式、金额/代码、表情替代文字、Markdown 列表、GitHub、图片、Bili 第 2 P、原楼引用和回复后可见内容；关联真实生成的 PNG、3 MiB 合成 PDF 和 TEX 文本附件。

- 网站 API 对访客和有待审回复者不返回秘密正文、附件或附件字节；作者和已有公开回复者可读。小程序读取模型在四种状态保留中文、公式、表情替代文字、列表、链接和原楼路径，对可见者显示三项附件。[模型结果](cross-client-v6-mini-result.json) · [API 样例生成脚本](cross-client-v6-capture.py) · [小程序检查](cross-client-v6-mini.cjs)。这不证明微信原生预览或 GUI 表现。
- 暂停中的旧 App 代码经离线依赖恢复后，四种身份 × 两种组件宽度的正文测试以及四项附件过滤观察共 **12 passed**。通过的附件断言是对现状的记录：可见者仅获得小 PNG，3 MiB PDF 与 TEX 被旧筛选器丢弃；因此**不能认为大附件和新格式兼容通过**。[组件脚本](cross-client-v6-app-test.dart) · [测试日志](cross-client-v6-flutter.log)。
- 另通过证书校验 HTTPS 只读获取运行中 v6 的合成主题 5 第 2 楼；小程序模型保留引用目标，旧 App 两种组件宽度点击引用后请求原楼，**2 passed**。该讨论的已批准题 `OP-000001` 可从网站新的反向关联接口查到，但旧讨论 `problemUids` 不含该编号；当前小程序和旧 App 阅读实现不调用该新接口，故**移动端尚无此类问题回链**。[小程序结果](cross-client-v6-live-mini-result.json) · [App 测试](cross-client-v6-live-app-test.dart) · [日志](cross-client-v6-live-flutter.log)。实际 v6 仅创建并退出临时测试会话，未改帖子。

环境为 Windows、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0；App 使用独立副本、离线缓存和 `--enforce-lockfile`。首次未设置镜像时，副本锁文件中的源地址被重写为 `pub.dev`；恢复原锁并指定 `pub.flutter-io.cn` 后按锁离线恢复。测试前后原 App 的源码、资源及锁文件与复制时摘要一致；小程序读取工具和 vendor 测试前后摘要一致。Flutter 版本查询时上游 Git 标签拉取失败，已安装 SDK 仍报告上述版本，离线测试通过。

以上为模型和组件级验证，部分样例使用站点 TestClient，实际 v6 引用以 HTTPS 捕获后注入组件；并非真实微信、小程序设备、Android/iOS 真机或真实历史数据库验收。还需处理旧 App 附件限制、移动端已批准问题回链、真实历史帖子和设备；L169 App 开发仍按用户原要求暂停。
