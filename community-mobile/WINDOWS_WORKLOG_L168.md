# L168：微信小程序楼层更正（2026-11-28）

## 完成内容

- 网站 `site_app/main.py` 的能力接口声明支持楼层更正；`site_app/writes.py` 扩展本人提交状态查询，按原请求标识返回更正编号、主题、楼层及当前待审/发布/退回状态和版本，不包含正文。不存在的请求返回 `found: false`；存在请求但记录异常时返回 `found: true`、`unavailable`，防止客户端误判未提交。`tests/test_post_corrections.py` 验证本人、他人、审核后和记录异常。
- 小程序新增 `pages/correction/index.{js,json,wxml,wxss}`，作者可从本人公开楼层进入，页面重新核对作者、楼层和版本；「我的」可打开更正记录及已有本机草稿。正文和理由可预览；按账号及来源隔离并保存草稿，另一楼草稿不会覆盖。保存待确认请求失败时不发送；网络中断后先按原标识查询，仅明确未找到时原样重试。异常回执、请求冲突和查询失败保留草稿；账号或服务变化不会向新账号泄露和提交旧内容，本机读取故障保留尚未保存的页面文字。用户可明确确认放弃本机草稿，该动作不撤回已经提交的更正。
- 修改 `app.json`、`pages/discussion/detail.{js,wxml}`、`pages/me/index.{js,wxml}`、`test/correction_submission.test.js` 和 `test/discussion_problem_navigation.test.js`；项目工具在首次运行新页时自动生成空的 `index.wxss`，已保留。更新网站和小程序 README、共享契约、验收及进度总表。

## 验证

- Windows；根目录 `. .\enter-community-env.ps1`。网站 Python 3.12、uv.lock，`uv run --locked pytest -q`：270 passed、1 条既有 Starlette 弃用警告。更正/能力相关专项 27 passed，回执专项覆盖身份隔离、审核后的当前状态及记录异常。
- Node 22：`node --test --test-reporter=spec community-mobile/miniprogram/test/*.test.js` 最终 402 passed、1 skipped；更正专项最终 22 passed，覆盖断网查询及相同请求重试、存储读写故障、并发页面、切换账号、撤下、失效回执、预览、放弃确认和旧服务。早期全量运行后继续补齐存储故障和损坏会话处理，最终固定代码后整套重跑。`wechat-local-check.ps1`：18 WXML、3 WXSS、31 JS，错误 0。
- 微信开发者工具 0.9.22 MCP 状态可用，游客工程为 `math-community`。受保护检查 `node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8995` 实际点击编译、观察到进程替换，首页读到两条新闻；最后一次仍采集 8 条微信 `SdkReport` 的 `ERR_CONNECTION_CLOSED`，脚本非零退出，日志可能含历史或重复，不能称所有页面或统计请求无错。
- 在独立 `127.0.0.1:18968` 和 `%TEMP%\math-community-l168.sqlite` 中，使用合成账号和 102#3。检查工具当前仅有 8995 游客首页及演示端口后，临时载入合成会话、在模拟器打开新页面，通过页面输入处理器填入正文和理由，再实际点击“提交更正”。最终后台返回公开版本 6、更正 5 次；独立 Chrome 网页核对同一楼最终正文与更正次数。截图 `acceptance/L168/wechat-correction-{input,confirmed}.png` 和 `website-same-correction.png`。这是同一合成账号在微信提交、网站公开读取，未验证 Flutter 对该新更正的实际界面，也未在真实手机或预审模式下实际走查。
- 测试前后核对游客项目、首页、端口和存储键；移除本轮合成会话后恢复 `http://127.0.0.1:8995` 新闻首页及两条新闻，没有清理用户缓存。隔离服务已关闭；原 8995/8996/8999 未重启。
- `. .\enter-community-env.ps1; node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两项 Flutter 联验通过，但既有联验不包含本轮更正提交。Flutter 源码未改；全量 271 passed/2 联验另跑及 Android debug 构建沿用 L167，不假称本轮重新执行。

## 限制与交接

- Flutter 尚无楼层更正提交与恢复界面；微信页面的预审、退回记录、真实断网、正式账号和真机需继续实测。当前“我的”更正记录可读取退回正文并复制；未提供将退回正文一键重投的功能。
- 演示 8995 运行旧后台，保存用户工作后须重启并迁移，才能使用新能力和回执；不同演示数据库不会互相同步。真实论坛、正式 AppID、邮件和服务器/iOS 均按项目计划等待相应条件；本轮没有推送、上传或部署。
- 原工程、本地 Git 快照和服务器检出互不自动同步；本轮源码、测试、记录和合成截图逐项同步独立快照，临时数据库、会话和脚本不纳入，快照号见根目录车道。隔离临时文件保留。
