# L81 小程序本人信息独立加载

日期：2026-11-27；Windows、Node 22.23.2、微信开发者工具 Nightly 2.01.2601082；合成账号与临时 SQLite。IDE 状态查询显示服务端口可用，实际窗口仍为 `pz-wx-catalog-de43`，未切换、重启或上传。

## 修改

- `miniprogram/pages/me/index.js`：本人发表、风评、通知、本人资料及公开资料独立请求和显示，不再等待其他请求完成；四个受保护接口任一返回 401 立即清除私人视图并保存待恢复草稿，其他迟到响应不得恢复旧数据。保留账号与服务隔离、资料编辑保护及原有失败提示。
- `miniprogram/test/me_parallel_refresh.test.js`：7 项专项测试覆盖单项悬挂、四个接口各自失效、换号后的迟到结果、输入保护和空状态。改动前实测发表请求挂起导致已返回的通知和资料仍处于加载状态。
- `miniprogram/test/me_session.test.js`：更新原有串行请求测试，使其验证并发开始后不会继续携带旧账号发出后续请求及不会接受旧结果。
- `miniprogram/test/participate.test.js`：在隔离网站真实接口前人为延迟发表响应，验证通知先显示，再恢复发表请求并验证账号资料。`miniprogram/README.md` 更新使用说明。

## 验收

项目根目录 `. .\enter-community-env.ps1` 后：

- 小程序目录 `node --test`：176 passed、1 skipped；包含以上隔离网站测试。
- `community-mobile\scripts\wechat-local-check.ps1`：16 WXML、2 WXSS、26 JavaScript 检查通过；不是微信 IDE 完整工程编译。
- `node community-mobile/scripts/joint_acceptance.mjs`：两项 Flutter 联验测试通过、隔离服务 `ok: true`，同一合成账号、讨论 102#3、问题 Q-A 和来源一致。
- Flutter 源码未变；Flutter 全量测试和 Android debug 构建沿用 L79。

## 限制与交接

每次刷新会并行发起五个读取请求；没有新增超时配置，任一挂起请求自身仍受微信网络环境与工具默认行为约束，但其他已返回分区可独立显示。微信开发者工具完整编译、模拟器视觉与真实弱网、读屏、版本和真机验收仍待执行；这些测试不能由 Node 模拟结果替代。资料输入只在页面仍存在时保护。独立本地 Git 快照按车道逐项同步核验，提交记录见 `SESSION_LANES.md`；服务器和原目录不自动同步，本轮未推送或发布。
