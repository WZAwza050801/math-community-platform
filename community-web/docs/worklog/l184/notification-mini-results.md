# L184-BZ 小程序更正通知回跳

2026-11-29；W5-07，承接 BY，不修改评论编辑器及暂停的 L169 App。

- 参考 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/Message/MessageSystem.tsx` 的消息类型和目标楼层传递；本站为私人更正审核记录自行实现目标识别，复用已有通知已读事务和小程序更正记录页，未复制上游 React 代码。
- `POST /api/v1/me/notifications/{id}/read?includeTargetType=true` 在用户授权及已读事务中可选返回 `correction_review` 或 `other`；不传参数响应仍只有原有 `id` 和 `read`。Bearer、Cookie CSRF、他人通知 404、重复已读和历史更正通知识别均有专项测试。详细契约及旧服务边界见 `docs/notification-targets.md`。
- 小程序拿到 `correction_review` 时打开更正页并加载本人记录；旧服务不返回字段时保留原楼回跳，未知类型停止跳转并提示。页面有已有更正草稿时，显示记录不覆盖草稿；离页/换号时复用现有异步请求保护。导航失败仍保留已读状态并提示重试。
- `%TEMP%/community-l184-notification-mini-v1.sqlite` 由 BY 合成库安全复制，18927；`notification-mini-integration.cjs` 通过真实隔离 HTTP 服务调用小程序页面逻辑，验证旧通知、回执目标、审核记录、本机草稿、旧版回执字段和另一账号 404。这是 Node 模拟 wx 环境，不是微信开发者工具 GUI 或真机。网页对同一隔离库在 Chromium/Firefox 的 1100×844 / 390×844 实际登录并已读打开更正记录；截图 `notification-mini-{chromium,firefox}-{1100,390}.png`。
- 网站通知/更正相关专项 20 passed；随后增加 Cookie CSRF 用例，新目标专项 4 passed，均 1 条既有依赖弃用提示。小程序全量 `node --test test/*.test.js`：417 passed / 1 skipped；本地编译器检查 18 WXML、3 WXSS、32 JS，错误 0。未切换或重载既有微信 IDE。
- 未验微信开发者工具实际页面、真实微信 AppID 或实体手机；旧 App 仍按原楼打开，L169 保持暂停。网页全站 783 passed 为本卡之前结果。本卡测试站 18927 和浏览器已关闭，未部署。
