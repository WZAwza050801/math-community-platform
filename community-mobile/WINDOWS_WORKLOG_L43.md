# L43 小程序阅读页返回复核

日期：2026-11-26。Windows，Node 22.23.2、Python 3.12 / uv；使用独立本机测试网站和合成 SQLite。

## 修改

- 新闻、讨论、开放问题和来源详情页离开后返回时重新请求服务端。重查期间立即清空旧正文、标题及相关入口；离开页面前发出的旧响应不会覆盖新结果。服务地址或夹具模式变化时清空旧内容并提示重试。新闻和问题页补充错误重试按钮。
- 讨论楼层确认可见后，在小程序渲染回调中请求滚动到对应楼层锚点；被撤下或不存在则不滚动且不使用旧分享标题。缺少或非法的对象 / 楼层编号显示链接不完整，不再默默打开默认演示对象。赞同或屏蔽的迟到提示不会覆盖返回后重新加载的讨论。
- 修改 `community-mobile/miniprogram/pages/discussion/detail.js`、`detail.wxml`、`pages/problems/detail.js`、`detail.wxml`、`pages/news/detail.js`、`detail.wxml`、`pages/source/index.js`、`utils/read_lifecycle.js`、`test/read_lifecycle.test.js`、`test/read_model.test.js`、本记录及根目录 L43 车道。

## 验收

- 根目录加载 `. .\enter-community-env.ps1`；小程序目录 `node --test`：**72 passed、1 skipped**（跳过项为 opt-in 实站检查）。覆盖四种详情返回复核、撤下前旧请求迟到、加载期间分享标题、缺失或非法链接及原楼锚点调用。
- 实站逻辑测试启动独立合成网站：打开 102#3，暂离页面后在该测试的临时 SQLite 中将第 3 楼标记撤下，再返回；页面重新读取为 `withdrawn`，不包含该楼正文，分享标题为通用标题，不再触发对该楼的滚动。另有根目录 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同一合成账号、问题及楼层，Q-A 仍 `pending_verification`。
- 根目录 `.\community-mobile\scripts\wechat-local-check.ps1`：16 个 WXML 和 22 个 JavaScript 检查无错误。安装的开发者工具本地 API 类型声明支持 `wx.pageScrollTo` 的 `selector`（最低基础库 2.7.3），项目配置基础库 3.6.0；这里只验证调用参数和模板编译，不等于模拟器实际滚动验收。
- 微信开发者工具当前活动窗口是另一项目 `pz-wx-catalog-de43`，未切换；本项目完整 IDE 编译、视觉定位和真机仍待验。Flutter 和 Android 源码未改，最新 App 的构建与 AVD 阅读结果见 L41。

## 同步

上述源码、测试与记录逐项核对哈希后同步至独立 `community-local-baseline`，提交号见根目录 L43 车道。仅本机提交，未推送，未更改服务器或正式研究库。
