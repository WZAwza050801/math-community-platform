# L184-BV 个人列表亮色对比度

2026-11-29；W5-05/W5-09 的局部改进。对照 `CC98-PWA@48a97c015072d5a257e3f9c2d5dcc7a7e4e31522/src/pages/Setting/Theme.tsx`：上游使用主题选择控件；本站沿用已有系统、亮色、暗色设置，没有复制上游代码或季节主题。

- 使用 `%TEMP%/community-l184-social-appearance-v1.sqlite`（从 BU 的隔离合成库经 SQLite backup 新建）、18931 服务、25 条合成主题和两条合成通知。无真实账号数据。
- 修复前计算：亮色按钮白字与青色背景约 2.80:1，普通链接约 3.51:1，面包屑与辅助文字约 3.99:1，均低于普通文字 4.5:1；失效错误文字约 4.10:1。暗色样例未发现同类问题。
- 为收藏、关注和通知三页添加局部 `private-list` 样式范围，调整亮色青色、辅助文字及错误文字变量；选中标签悬停时保持白字。示例：按钮白字约 6.69:1、链接约 5.54:1、辅助文字约 5.25:1。暗色与其他页面的变量不变。资源 URL 增加版本以避免继续读取旧 CSS。
- `social-appearance-audit.js` 在 Chromium 和 Firefox 的 1100×844 / 390×844，按系统亮/暗模式检查三页常规内容、两种无效游标状态与通知筛选空态；采样标题、链接、按钮、输入和辅助文字，对直接文本取计算色及最近不透明背景进行对比，检查页面无水平溢出、Tab 焦点轮廓存在及当前关注标签悬停颜色。两浏览器无 JS 另核对窄屏关注页亮色的选中标签。通知普通页包含合成待处理通知。
- 截图 `social-appearance-{chromium,firefox}-{bookmarks,following,notifications}-{light,dark}-{1100,390}.png`；小屏尺寸模拟不是实体手机。检查只覆盖所选元素、合成样例及计算色，不包含屏幕阅读器、透明叠色、图片中的文字或全站对比度。
- `.venv/Scripts/python.exe -m pytest -q tests/test_appearance_web.py tests/test_following_feed.py tests/test_bookmarks_list.py tests/test_notification_inbox.py --tb=short`：12 passed，1 条现有依赖弃用提示。此前 783 项全站回归发生在本卡变更前，不计为当前全站结果。本卡浏览器与服务已关闭，未部署。
