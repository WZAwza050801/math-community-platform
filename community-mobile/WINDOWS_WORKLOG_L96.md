# L96 小程序公开附件阅读

日期：2026-11-27；Windows、Node 22.23.2、微信开发者工具 Nightly 2.01.2601082 自带 WXML/WXSS 编译器，合成账号与隔离 SQLite。

## 修改

- `miniprogram/utils/attachments.js` 与 `read_model.js`：只接受有有效编号、同源固定相对路径、PNG/PDF 类型、非空名称及不超过 2 MiB 的附件元数据；旧响应没有附件时显示空列表，错误地址不提供操作入口。
- `pages/discussion/detail.js` / `detail.wxml`：公开楼层展示附件按钮。点击时重新读取对应讨论与楼层，校验附件仍在同一楼层，再调用 `wx.downloadFile` 下载，PNG 调用 `wx.previewImage`，PDF 调用 `wx.openDocument`。下载失败、撤下和无可用预览时提示；防重复点击、离页和切换服务后的旧回执触发预览。离线夹具只有描述，提示连接网站。
- `test/discussion_attachments.test.js` 与 `test/participate.test.js`：覆盖正常图片/PDF、错误路径、大小和类型、撤下、服务切换、离页、离线、下载与打开失败。前五项新增测试在实现前因入口缺失和元数据未过滤而失败。隔离站测试真实下载两种合成字节，再模拟楼层撤下并确认不会继续下载或打开。
- 小程序 README、网站 README 和共用契约更新实际范围。开发者工具随附小程序 API 类型声明提供 `downloadFile` 的状态码和临时路径、`openDocument` PDF 类型与菜单开关、`previewImage` 菜单开关；腾讯云文档亦描述使用 `downloadFile` 获取临时资源。未向这些接口传入会话令牌。

## 实际验证

- 根目录 `. .\enter-community-env.ps1` 后，在小程序目录执行 `node --test --test-reporter=spec`：211 passed、1 opt-in skipped、0 failed。新增隔离站用例下载到 PNG 魔数和 PDF 文件头，模拟楼层撤下后直达附件返回 404。原生微信预览由测试替身模拟，不能作为界面验收。
- `community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、28 JavaScript，错误 0；不是微信 IDE 整工程编译。
- `node community-mobile\scripts\joint_acceptance.mjs`：`ok: true`，三端同一楼层附件 ID 与现有阅读/发表路径保持一致；该联合脚本不验证微信原生预览。网站和 Flutter 业务代码未改，完整网站/Flutter 测试及 Android 构建沿用 L95。

## 限制与版本

微信开发者工具目前打开其他工程，未切换或上传；本工程 IDE 编译、临时路径、图片/PDF 原生界面、关闭后返回和微信真机均未验。小程序正式环境需要可访问的 HTTPS 与下载合法域名，临时文件由微信管理；现有本地 8000 服务是旧进程，需使用新版服务及新建合成库才能看到附件。附件仅为公开合成样例；上传、私有附件、短期授权和真实论坛适配尚未实现。项目文件需逐项同步独立本地 Git 快照，提交号见车道；原工程、快照与服务器不会自动同步，未推送或发布。
