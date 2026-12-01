# L129 微信当前演示编译检查

2026-11-27，Windows，Node 22.23.2，微信开发者工具 Nightly 2.01.2601082，游客小程序。仅使用本机合成演示数据；未上传、发布或修改服务器及正式研究库。

## 修改

- `scripts/wechat-compile-check.mjs` 为受保护的真实 IDE 编译检查增加 `--demo-port 8999`；旧命令默认仍是 8998。只接受已登记的 8998、8999，所指定端口与当前小程序连接不同则在重载前拒绝。原有单一项目、单一新闻页、游客开发版和无社区账号/草稿缓存等检查保留。
- `scripts/wechat-compile-check.test.mjs` 增加参数白名单、端口不匹配和 8999 重新加载的测试；小程序 README 更新实际端口和复验方法。
- 切换前只读检查当前页面为新闻首页、游客开发版、8998、没有其他社区缓存；随后调用小程序页面方法进入“我的”，核对未登录及无资料编辑，设置端口输入并调用切换方法，以 IDE 鼠标事件点击原生“确认切换”对话框。切换成功后返回新闻。该过程包含程序调用页面方法，不等同于人工逐项操作；未清除缓存或其他项目。当前微信开发工具保存 8999，原 8000/8998/8999 网站服务均保留。

## 验证

- 根目录 `. .\enter-community-env.ps1` 后执行 `node --test community-mobile/scripts/wechat-compile-check.test.mjs`：6 passed。先写参数测试时因新导出尚未实现失败，随后实现并通过。
- `node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999` 对当前游客项目实测：点击编译、运行进程替换、新进程读取 `http://127.0.0.1:8999` 的 2 条新闻；随后从模拟器新闻页 DOM 确认含“学院简讯”和“热帖”文字。这不等同于完整人工、真机或全部页面验收。
- 采集到 4 条 `https://report-online.sh.wxgateway.com/SdkReport` 的 `net::ERR_CONNECTION_CLOSED` 错误，可能重复或回放；另有游客模式、未检查合法域名与 SharedArrayBuffer 提示。运行包装器最终返回非零（1）；代码在观察到错误时设置 Node 退出值 2，但本次未单独捕获 Node 的 `$LASTEXITCODE`，不把此轮报为全绿，也不把统计请求错误说成小程序模板编译错误。
- 当前为 8999 时指定 8998，脚本在编译前拒绝并返回 1；指定未登记 8000 也在连接前拒绝并返回 1。
- `community-mobile/miniprogram` 下执行 `node --test test/*.test.js`：303 passed、1 skipped（可选实时用例）；根目录执行 `community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。网站与 Flutter 的全量结果沿用 L127/L126，本轮未重新构建 Android。

## 交接

本轮脚本、测试、小程序 README 和本记录同步到独立 `community-local-baseline` 并本地提交；提交号见根目录车道及进度表。已有演示数据库、APK 和服务器检出不自动同步。微信 SDK 统计网络问题、完整人工旅程、真机、正式 AppID 及正式域名仍待分别验证。
