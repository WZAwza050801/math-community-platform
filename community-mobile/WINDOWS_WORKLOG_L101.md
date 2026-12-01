# L101 待确认回复和修订的恢复编辑

日期：2026-11-27。Windows、Python 3.12、Node 22、Flutter 3.50.1；使用合成账号和隔离 SQLite，不连接正式研究库。

## 修改

- 小程序 `pages/composer/index.js` / `index.wxml`：回复或修订待确认时提供“已核对，继续编辑”。弹窗说明原提交可能已经生效、重发可能重复；明确确认后先保存原正文和新请求标识，恢复编辑但不发送。取消、离页、切换账号或服务、草稿被其他页面修改、保存失败不覆盖原待确认记录。
- 小程序待确认回复现在记录原主题、楼层和摘录，重新打开时优先恢复原位置。旧版待确认草稿若缺少原楼层，可继续查询既有回执，但查询不到时不猜测楼层、不重发，也不自动恢复引用；需要用户核对原记录。可编辑的回复草稿再次打开时也保留原目标。
- Flutter `app/lib/read_path.dart`：回复与退回修订提供相同的确认入口；先以原本机记录版本安全保存，再更新页面。确认取消、切换账号、磁盘保存失败保持原待确认草稿；不自动重新提交。保留话题、楼层、摘录和修订版本。
- 小程序 `test/pending_edit_recovery.test.js`、`test/participate.test.js` 与 Flutter `test/pending_edit_recovery_test.dart` 覆盖恢复行为；修改两端 README 与 Mac 交接。

## 验证

根目录 `. .\enter-community-env.ps1` 后：

- 小程序旧实现专项先复现缺少恢复入口，以及重开楼层被替换、旧草稿缺少楼层仍重发、新提交未保存原楼层。`node --test --test-reporter=spec`：247 passed、1 opt-in skipped；`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、29 JavaScript，错误 0。
- 小程序隔离站实测：已有请求标识指向另一讨论时，查询不会误报成功或重发；人工确认后保留正文，只有再次提交才在讨论 102 的第 3 楼创建引用回复。首次将合成回复写入公开讨论导致其他测试的热帖排序改变；将预置回复改用先审讨论后全量通过。
- Flutter 恢复测试对回复和修订覆盖确认、取消、切换账号及磁盘写入失败；测试开发期间修正了测试等待异步磁盘写入的时序。`flutter analyze --no-pub` 无问题；`flutter test --no-pub --concurrency=1 --reporter expanded`：177 passed、2 联验跳过。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功：`app/build/app/outputs/flutter-apk/app-debug.apk` 226,518,731 字节，SHA-256 `69C56436EC2403D5550AA8DF55C2952F3701F22D178126625469DF4BEE518670`。`adb devices` 未列出设备，本轮未安装。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，两个 Flutter 联验通过；同一合成账号、问题 Q-A、讨论 102 第 3 楼与来源一致，Q-A 保持 `pending_verification`。网站代码本轮未改，网站全量沿用 L100 的 135 passed；微信 GUI、实体设备和真实弱网不在该结果中。

## 限制与交接

确认恢复不等于原提交不存在，用户仍应先核对本人发表，否则再次提交可能重复。缺少原楼层的旧小程序待确认草稿没有自动恢复引用流程。微信开发者工具 GUI、微信及 Android 真机、Mac/iOS 和真实论坛尚未验收；代码级测试不等于真实网络故障或设备实测。旧网站进程不会自动加载新代码。

项目文件需逐项同步到独立本地 Git 快照，提交号见根目录 `SESSION_LANES.md`。原目录、快照和服务器检出不会自动同步；未推送或发布。
