# L184-BQ 数学源码附件

2026-11-29，Windows；使用独立合成库 `%TEMP%/community-l184-math-source-v1.sqlite`、`127.0.0.1:18936`。修改前八种源码、文献文件和网页选择器均未支持；`tests/test_math_source_attachments.py` 先行验证得到 10 项失败。

新增 `.lean`、`.v`（Coq 等文本源码）、`.agda`、`.thy`、`.sage`、`.wl`、`.f90`、`.bib`，网页选择器与服务端扩展名清单一致。沿用 UTF-8 或 GB18030 解码检查、非空和 NUL 限制、单文件 20 MiB、最多 10 个及现有附件授权；源码作为 `text/plain` 下载，保留 `Content-Disposition: attachment`、`nosniff` 和沙箱响应头。大小写扩展名、GB18030 BibTeX、二进制伪装及未知扩展名也经测试；未执行这些文件或验证证明语义。

参考 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UbbEditor/components/index.tsx` 的附件插入，以及 [FriendsOfFlarum/upload 的类型白名单和多文件上传规则](https://github.com/FriendsOfFlarum/upload/blob/1.x/README.md)；本站按既有存储和鉴权实现，未复用第三方代码。网页测试在 Chromium 158 和 Firefox 159 的 1100×844、390×844 视口，以程序化文件选择上传八个不同样例、插入正文、刷新恢复草稿、整篇预览、发表和逐字节下载；浏览器表单将换行提交为 CRLF，验收比较时只将 CRLF 规范为 LF。脚本与截图为 `math-source-attachments-browser.js`、`math-source-attachments-{chromium,firefox}-{1100,390}-{preview,published}.png`。这不是操作系统文件选择器或移动真机验收。

`math-source-attachments-mini.cjs` 使用未修改的小程序 `discussionView` 模型读取四个实际隔离 API 回复，八类文件均保留元数据，并通过隔离 HTTP 校验下载长度；小程序界面按现有 `text/plain` 分支提示到网页版下载。对应小程序附件测试 14 passed；并非微信开发工具或实体微信验证。L169 App 车道暂停，现有 App 附件筛选不显示这些 `text/plain` 文件，未改其源码。

自动检查：新格式与既有附件、公开读取和回复可见专项合计 69 passed；最后调整测试文件的导入后新格式专项 10 passed，既有依赖弃用提示各 1 条。此前网页全站 769 passed 是本卡修改前结果，本卡未重跑全站。独立服务及浏览器已关闭，未部署。部分终端截图中 8 个附件位于预览正文之前，窄屏可能需要滚动才能看到预览内容，应单独核查交互。
