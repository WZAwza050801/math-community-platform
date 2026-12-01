# L184-CA 投稿审核通知回跳

2026-11-30；W5-07，延续用户要求先推进其他功能，未修改评论编辑器或暂停的 App。

- 参考 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/Message/MessageSystem.tsx`：系统消息承载目标主题和楼层。本站有私人待审/退回投稿，需进入本人记录，未复制上游代码。微信官方 `wx.pageScrollTo` 文档链接为 <https://developers.weixin.qq.com/miniprogram/dev/api/ui/scroll/wx.pageScrollTo.html>；本次工具无法打开该页，实际微信运行时仍须验证。
- 实际通过投稿和站务审核接口产生退回主题。修复前小程序收到审核通知后尝试打开未公开原楼；已读接口可选类型在保留默认响应的前提下增加 `submission_review`，小程序收到后刷新本人记录并定位“我的发表”。其余审核目标遵循网页既有分类；非审核通知仍为 `other`。旧服务不返回新字段时保留旧路径，只认识更正类型的旧版小程序会拒绝未知类型而不会跳错，需要升级。
- 真实退回流程的测试先失败再通过。网页通知/发布/待审回复专项 38 passed；最后增加普通通知边界后目标专项 5 passed。小程序全量 420 passed / 1 skipped（在新增换号边界和失败提示隔离前），最终通知专项 17 passed；最终本机模板、样式与 JS 检查 0 错误。包括退出和换号后的迟到回执，以及滚动失败提示不会被列表刷新清除。
- `%TEMP%/community-l184-submission-notice-v1.sqlite` 为新建隔离合成库，18926；`submission-notice-mini.cjs` 经真实 HTTP 服务驱动小程序 JS，在 Node 模拟 wx 环境核验目标、刷新后的退回理由和旧回执。这不是微信开发者工具 GUI 或真机。
- Chromium 与 Firefox 分别在 1100×844、390×844 实际登录，网页通知直达本人发表及退回原因通过，截图为 `submission-notice-{chromium,firefox}-{1100,390}.png`。Chromium 1100 另实际标记已读并打开通过；首次浏览器脚本误选已读通知，因没有已读按钮而超时，改为测试直达链接后四种组合通过。更正：本阶段原记录误称服务端只产生主题审核通知；后续 CB 核实已有回复审核通过通知并补齐分流，见 `reply-notice-results.md`。
- 小程序页面滚动、真实软键盘和微信兼容版本未作 GUI/真机验收；旧 App 及真实跨端待暂停车道恢复。网页全站 783 passed 为本卡之前结果。本卡服务及两浏览器已关闭，未部署。
