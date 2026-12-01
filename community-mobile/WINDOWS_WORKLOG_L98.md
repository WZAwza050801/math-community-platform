# L98 微信开发者工具本机演示切换

日期：2026-11-27；Windows、Node 22.23.2、微信开发者工具 Nightly 2.01.2601082 自带编译器；合成账号和隔离 SQLite。

## 修改

- `miniprogram/utils/dev_environment.js` 和 `app.js`：仅当平台为微信开发者工具、账号环境为 `develop` 时读取本地保存的演示端口；端口只能是 1–65535，目标固定为 `127.0.0.1`。体验版、正式版和真机忽略演示端口。
- `pages/me/index.js` / `index.wxml`：开发工具开发版显示“本机演示连接”，用户输入端口并确认后切换。先保存配置，保存失败不切换；成功后清理显示中的旧账号资料并重新读取会话。现有会话规则不把原令牌发给新服务，原服务草稿按账号和服务保留；未保存的个人资料输入会清空。确认取消、页面离开、输入或环境变化后不执行旧确认。
- `community-web/start-demo-8997.cmd`：双击可在 8997 启动独立的本机合成演示站；已有的 `start-demo.ps1` 更新端口冲突提示。网站及小程序 README 说明操作、数据位置和限制。
- `test/dev_environment.test.js`、`test/participate.test.js`：覆盖环境限定、非法输入、确认取消、存储失败、旧确认、服务间会话及草稿隔离。新专项在实现前因启动与切换入口缺失失败；两隔离服务使用同一演示账号验证切换过程。

## 实际验证

- `. .\enter-community-env.ps1` 后小程序目录 `node --test --test-reporter=spec`：218 passed、1 opt-in skipped、0 failed。两独立网站实测切换后没有向新服务发送旧令牌，切回原服务登录后原草稿恢复；模拟会话写入失败时也不会向新地址发送旧令牌。
- `community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、29 JavaScript，错误 0；不是微信 IDE 整工程编译。
- `node community-mobile\scripts\joint_acceptance.mjs`：`ok: true`，原有跨端合成阅读、发表与附件元数据回归通过。
- 实际运行 `start-demo-8997.cmd`：8997 `/health/live` 为 live，首页 2 条新闻、10 条热帖，讨论 102 第 3 楼含合成图和 PDF；期间原 8000 服务仍为 live。再次运行 8997 启动命令时按预期报告端口被占用，两个服务仍可读取。测试完成后正常停止本轮 8997 进程，演示数据库留在 `%LOCALAPPDATA%\MathCommunityDemo\demo-8997.sqlite`；原 8000 进程未停止。

## 用户操作和限制

在资源管理器双击 `community-web\start-demo-8997.cmd` 并保持窗口打开；在微信开发者工具打开 `community-mobile\miniprogram`，编译后到“我的 → 本机演示连接”，输入 `8997` 并确认，再返回新闻页阅读。演示登录账号 `lin.an@campus.example`，口令 `fixture-password`，只用于合成数据。切换端口不会通知原服务器退出；本机令牌按现有规则清除，原服务草稿保留。

开发者工具当前仍是其他工程，未切换或上传；本项目 GUI 是否显示入口、完整编译、模拟器网络及原生附件预览仍需实际验证。真机不能用开发机的 127.0.0.1；真实身份、合法域名和 HTTPS 另行配置。项目文件需逐项同步至独立本地 Git 快照，提交号见车道表；原工程与快照和服务器不自动同步，未推送或发布。
