# L92 小程序举报未提交草稿

日期：2026-11-27；Windows、Node 22.23.2，合成账号和隔离数据库。

## 修改

- `miniprogram/pages/report/index.js`、`index.wxml`：未提交草稿按账号、服务与楼层保存在本机；恢复、手动清除、存储失败和并发变化均有提示。待确认举报与草稿分开，恢复时查询已有回执，避免直接重复发送。
- `miniprogram/pages/me/index.js`：账号注销确认后按原有快照规则清理该账号、该服务的举报草稿，不清理其他账号或服务。
- `miniprogram/test/report_draft.test.js`、`report_closure_cleanup.test.js`：检查草稿恢复、隔离、并发页面、存储失败、待确认去重和定向注销清理。`miniprogram/README.md` 更新行为及限制。

## 实际验收

- 根目录 `. .\enter-community-env.ps1`，小程序目录 `node --test --test-reporter=spec`：199 passed、1 opt-in skipped、0 failed。
- 根目录执行 `community-mobile\scripts\wechat-local-check.ps1`：17 个 WXML、2 个 WXSS、27 个 JavaScript，错误 0。该检查不代表微信 IDE 完整工程编译或页面运行。
- `node community-mobile\scripts\joint_acceptance.mjs`：隔离网站、小程序及 Flutter 的共享账号、讨论、来源、数学状态和两端发表检查 `ok: true`；本项不覆盖微信界面中的草稿交互。
- 只读 MCP 状态查询成功，开发者工具当前打开其他项目 `pz-wx-catalog-de43`，未切换或上传；本项目 IDE 编译、模拟器交互和微信真机仍待单独验收。

## 限制和版本

草稿存在微信本机缓存，未额外加密；缓存清理、换设备或卸载可能丢失，不能代替服务端同步。真实账号、微信身份、真机和跨设备注销清理尚未验证。原目录与独立 `community-local-baseline` 和服务器不自动同步；本车道项目文件需逐项同步至本地快照，提交号见车道表。未推送或部署。
