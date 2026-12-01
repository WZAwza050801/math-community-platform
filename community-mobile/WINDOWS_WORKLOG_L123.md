# L123 微信开发工具可复验编译检查

2026-11-27，Windows，Node 22.23.2，微信开发者工具 Nightly 2.01.2601082，游客小程序，运行基础库 3.18.1。仅使用原数学社区工程与本机合成演示，不上传、不发布、不改服务器或正式数据。

## 修改

- 新增 `community-mobile/scripts/wechat-compile-check.mjs`：只连接现有 CDP 窗口，以准确项目路径和窗口关系确认目标；核对游客开发版、新闻页、8998 本机演示和没有其他 `community.*` 缓存后，通过 IDE 编译按钮发送一次按下与释放。确认小程序运行目标 ID 变化，再等新闻页从 8998 读取两条合成新闻，采集此后可见的运行日志。不重启 IDE，不调用上传或自动修改源码。重新加载会影响页面临时状态，因此运行前仍须保存编辑器及其他未保存输入，并避免其他人同时操作；脚本不能检查所有缓存或未保存内容。
- 新增 `community-mobile/scripts/wechat-compile-check.test.mjs`：覆盖错误工程、多个窗口/运行目标、登录及草稿、非预期页面或服务、非游客/非开发版、运行目标未替换、启动期临时异常、错误日志不能伪报成功。并更新小程序 README 的运行条件和返回状态。
- 退出码 0 表示有限检查通过且采集窗口未见错误；2 表示页面检查通过但发现错误日志；1 表示检查未完成。日志可能由 CDP 回放或重复，不覆盖全部启动过程及其他页面，不能据此宣称项目无任何错误。脚本固定检查当前游客 8998 演示及两条新闻，不可直接用于真实账号、其他项目或生产服务。

## 本机结果

- 根目录 `. .\enter-community-env.ps1` 后，`node --test community-mobile/scripts/wechat-compile-check.test.mjs`：5 passed；`node --check community-mobile/scripts/wechat-compile-check.mjs` 通过。首次运行新增检查时，页面进程已替换但尚未完成初始化，读取抛错并退出 1；未自动重复点击。随后增加只读等待及失败场景测试，复核页面和会话状态后再次运行。
- `node community-mobile/scripts/wechat-compile-check.mjs --compile` 对现有窗口实测：编译按钮已触发、运行目标已替换、8998 新闻页读取到两条合成数据；日志出现 `https://report-online.sh.wxgateway.com/SdkReport` 的 `net::ERR_CONNECTION_CLOSED`，采集到的条数含可能重复的日志，退出码 2。独立 MCP 日志检查也报告该来源的连接错误；不能把 2 当成编译语法错误，也不能忽略日志并报告全绿。
- `.\community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0；`test-wechat-local-check.ps1` 验证损坏的模板、样式、导入及脚本会被检测。页面编译出错后仍需要人工/开发代理根据这些诊断修复并重新运行，自动修复与完整的 WaterTian automator 闭环未接通。
- 本轮未修改网站、小程序业务源码和 Flutter，完整网站 202、Flutter 197、Android debug 构建沿用 L121；小程序 295 passed / 1 skipped 沿用 L122。用户演示站 8000 和 8998 保持运行，当前游客工程仍指向 8998；实体微信/Android、真实 AppID、Mac/iOS 和真实论坛等未验。

## 版本与交接

新增脚本、测试、小程序 README 和本记录需要同步独立本地 Git 快照 `community-local-baseline`。根目录车道和进度表、工具安装、当前窗口、演示数据库不属于快照；原目录与服务器检出不自动同步，本轮不推送或发布。
