# L184-BU 关注与收藏列表键盘验收

2026-11-29；W4-06/W5-09 的既有功能复验，不修改产品代码。参考 CC98 桌面 `Forum@d25e2e41/Components/UserCenter/MyFavoritesPosts.tsx` 和移动 `CC98-PWA@48a97c01/src/pages/MyFollow/index.tsx` 的收藏列表与关注分流；未复制代码，未运行上游站点。

- 使用全新隔离库 `%TEMP%/community-l184-social-focus-v1.sqlite`、站点 18932、两个演示账号、25 条合成公开主题；`social-focus-seed.py` 拒绝覆盖已有库。
- `social-focus-browser.js` 在 Chromium 及 Firefox 的 1100×844、390×844 分别测试收藏和关注用户列表：键盘触发首屏 20 条至末页 25 条；模拟一次 HTTP 500 后保留原列表、焦点及重试，末页焦点落在状态消息；700ms 延迟中主动移开焦点，响应不抢回。换到另一合成账号后核对其页面不包含样本标题。
- 关闭 JavaScript 后，两浏览器、两宽度均可用 Enter 打开原生 GET 下一页，第二页显示 5 条；切换账号后同样核对样本标题不可见。截图 `social-focus-{chromium,firefox}-{bookmarks,following}-{1100,390}.png`。
- 首次测试脚本选中了隐藏状态区链接，焦点未实际移动，因而报告失败；定位到可见面包屑链接并先断言成功聚焦后重跑通过。该首次失败不是产品缺陷。
- `python -m pytest -q tests/test_following_feed.py tests/test_bookmarks_list.py tests/test_social_follows.py --tb=short`：9 passed，1 条既有依赖弃用提示。全站 783 passed 是之前 L184-BS 的结果，本卡没有修改产品代码。
- 未覆盖实体设备、屏幕阅读器、真实断网或上游同条件性能。浏览器和隔离站点已关闭，夹具及截图保留；未部署。
