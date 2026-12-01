# L184-BX 我的发表会话保护

2026-11-29；W5-02，使用已有本人页面保护，不修改评论编辑器。

- 对照 CC98 `Forum@d25e2e41bbd7ebe08a2a90160ecc09eb50604d20/Components/UserCenter/Navigation.tsx` 的本人主题、回复入口；上游 React 页面没有提供本站的会话切换保护，直接复用本站已有 `private-page-session.js`，没有复制上游代码。
- 改动前，隔离库中 A 用户打开“我的发表”后在另一个标签页切换成 B 用户，回到旧页面仍可见 A 的退回理由、待审回复和未提交的主题修订；`posts-session-repro.js` 记录三个可见结果。正常向服务器发新请求仍按账号隔离。
- “我的发表”复用账号核对：切换、退出或页面返回时隐藏旧内容，核对失败提供重试；明确换号后旧页面及旧表单不再恢复。为防丢失，原账号再次验证后只提供修改过的主题修订文字供复制，并在新标签页重新打开最新页面。清空原文也是修改；未修改的原文不出现找回入口。恢复文本作为只读 textarea 值，不执行 HTML。旧令牌不会作为新会话令牌使用，服务端 CSRF 校验不变。
- 关联附件名称和链接也随整块本人页面隐藏；读取附件仍由服务端独立鉴权。渲染时从已认证请求传递原账号标识，避免页面核对使用其他账号标识。
- `%TEMP%/community-l184-posts-session-v1.sqlite`、18929，Chromium/Firefox 1100×844 和 390×844 的 `posts-session-browser.js` 检查换号、错误账号、网络故障、迟到响应、切回原账号、包含 HTML 的文字、清空修订、未修改修订、新标签新令牌、再次换号与无 JS 原账号读取。截图 `posts-session-{chromium,firefox}-{1100,390}.png`。另用独立合成申诉记录在两浏览器两宽度复验原有申诉找回及收藏、关注、通知、更正、屏蔽页面的换号保护。
- `node --check site_app/static/private-page-session.js` 通过；`tests/test_my_posts_session.py tests/test_writing_csrf.py tests/test_appeal_adjustment.py tests/test_help_web.py` 41 passed；`tests/test_html_flow.py tests/test_pending_reply_review.py tests/test_pdf_preview.py tests/test_account_navigation.py tests/test_visibility_closure.py` 56 passed；各有 1 条既有依赖弃用提示。
- 已发送到浏览器的内容不能被服务端撤回；页面保护依赖 JavaScript 和触发焦点/可见性或跨标签通知事件。禁用脚本时须重新打开页面以核对账号。未提交修订只留在原标签页内，刷新或关闭后不能由此功能找回。未测实体设备与屏幕阅读器。之前全站 783 passed 早于 BV/BW/BX；本卡未跑全站。18929 和本卡浏览器已关闭，未部署。
