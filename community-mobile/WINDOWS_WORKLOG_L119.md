# L119 举报处理站内通知

2026-11-27，Windows，Node 22.23.2、Python 3.12/uv、Flutter 3.50.1；微信开发者工具 Nightly 2.01.2601082、游客项目、基础库 3.18.1。只使用隔离临时 SQLite 与合成账号，没有上传或正式发布。

## 问题与修改

L118 增加本人举报进度，但用户需主动刷新才能知道处理完成。`community-web/site_app/writes.py` 现在在站务处理举报时，为仍有效的举报人写一条站内通知：只包含本人举报编号及通用“已处理”，成立和关闭使用相同措辞，不暴露处理理由、分值或结果。通知不附公开楼层目标，用户可在“我的举报”核对；已注销账号不新增该通知。

通知与处理决定、账本及既有被处理人通知在同一事务；同一请求重放不重复写入，并发竞争只有一份结果。新增通知失败则整个处理回滚。网页通知页及标记已读响应补充 `private, no-store`；无目标通知按钮显示“标为已读”。Flutter 通知列表无目标时不再显示 `null/null`；小程序“我的举报”增加主动刷新入口。

## 验收

- 网站 `uv run pytest -q`：201 passed、1 条已有第三方弃用警告。全量完成后，为现有并发测试增加了单通知断言并新增通知失败回滚测试，两项分别复测通过；`test_governance.py` 同时验证关闭与成立的相同文本、重复请求、账号隔离和已注销举报人不通知。
- 根目录 `. .\enter-community-env.ps1` 后，小程序 `node --test community-mobile/miniprogram/test/*.test.js`：293 passed、1 skipped；`.\community-mobile\scripts\wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。隔离站测试验证小程序读取并标记通知已读，不进入无目标讨论。
- Flutter `flutter test --no-pub --concurrency=1`：197 passed、2 联验用例跳过；`flutter analyze --no-pub` 无问题。无目标通知 widget 测试先复现 `未读 · null/null`，修复后通过。
- `node community-mobile/scripts/joint_acceptance.mjs` 两项 Flutter 跨端联验通过，Flutter 用同一合成账号读到举报处理通知，且未附楼层目标。
- 微信开发者工具连接隔离 18959 站，合成账号举报、站务处理后，实际显示通知并可标为已读，保持在“我的”页面；此过程通过 CDP 调用页面方法和读取渲染层，不等于人手点击或真机验收。首次一次性验证脚本有语法错误，未运行或写入，修正后通过。合成会话已清除、连接恢复 8000，18959 服务已停止。
- `flutter build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8000` 成功；APK 226,543,497 bytes，SHA-256 `D30EBD4020B49A0D04F3227A9EF28F81D699F5CB4CE9028EECF3C80A6FC04ECE`。上一包备份于系统临时目录 `community-l119-previous-debug.apk`。本轮没有连接 Android 实体机，也没有对该新包进行 AVD 安装验收。

## 交接

8000 演示服务仍是旧进程，需要方便时重启以加载新通知逻辑；测试期间没有停止或写入该服务。站内通知不会自动向微信或邮箱推送；真实身份、论坛、微信和 Android 真机、Mac/iOS 及正式运营政策待各自条件。

原工作目录 `community-web` 和 `community-mobile` 与服务器检出不自动同步；本轮源码、测试和交接已同步独立 `community-local-baseline` 并校验 SHA-256，未推送或修改服务器。
