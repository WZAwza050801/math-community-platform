# L138 小程序专题返回定位

2026-11-27，Windows；Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0、Python 3.12 / uv、微信开发者工具 Nightly 2.01.2601082 游客模式。仅使用隔离合成数据与 8999 本机演示，没有上传、发布或修改服务器研究库。

## 修改

- `miniprogram/pages/community/detail.js`、`detail.wxml`：打开讨论前测量首个可见讨论，测量不可用或超时以点击项为退路；返回时在相同专题、排序与数据来源下重新核验此前访问过的页数，按讨论编号定位。置顶项以最后一页响应重新核对；内容撤下、快照失效、普通网络失败与迟到回调分别处理，避免恢复另一条或显示无法核验的旧讨论。
- 更新 `miniprogram/test/community_detail.test.js`、`test/participate.test.js`、小程序 README、验收记录和本日志；位置只覆盖从讨论返回，不承诺前后台切换或重启后恢复。`scripts/joint_acceptance.mjs` 的两次 Flutter 调用增加 `--no-version-check` 和 `--no-pub`，使用已恢复的锁定依赖，避免联验中途联网检查或改动依赖；首次使用前应按 App README 恢复依赖。

## 验证

- `node --test test/community_detail.test.js`：23 passed；隔离网站 `node --test --test-name-pattern='community return rechecks' test/participate.test.js`：1 passed，以每页两条验证“最新发表”排序下跨页重读及定位。`node --test test/*.test.js`：348 passed、1 skipped。`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。
- 开发者工具 `node community-mobile/scripts/wechat-compile-check.mjs --compile --demo-port 8999` 观察到运行进程替换与两条新闻；日志采集到 5 条微信 `SdkReport` 连接关闭错误，脚本非零。随后通过模拟器渲染层鼠标事件进入数论专题并点击讨论 104，观察到讨论页打开、专题页保存首个可见讨论 101 的位置标识；未验证实际返回定位。此前自动返回异常见 L136。
- 跨端联合验收首次在 Flutter 步骤等待 120 秒后超时；核对本次遗留进程发现 Flutter 正等待 `git fetch --tags`，随后相关进程自行退出。按本机 Flutter SDK 源码确认 `--no-version-check` 可以跳过该联网版本检查；调整脚本后 `node community-mobile/scripts/joint_acceptance.mjs` 返回 `ok: true`，两项 Flutter 联验通过，合成账号、讨论 102#3、问题 Q-A 和来源一致；总体证据撤回后 Q-A 保持 `pending_verification`。
- Flutter 共用代码本轮未修改，沿用 L137 的 Flutter 全量 234 passed、Android debug 构建和模拟器走查。

## 下一步与版本

继续实现 Flutter 专题返回位置；排查微信开发者工具返回异常。微信真机、正式 AppID、Android 实体机与 Mac/iOS 仍需验收。原目录、独立本地 Git 快照和服务器检出不会自动同步；本轮快照号见根目录车道与进度表。APK 和演示数据库不进入快照。
