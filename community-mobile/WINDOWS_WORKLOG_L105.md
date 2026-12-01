# L105 申诉复核调整扣分

日期：2026-11-27；Windows、Python 3.12、uv 与锁文件、Node 22、Flutter 及项目锁文件。只使用隔离 SQLite 和合成账号，没有操作真实平台或研究库。

## 实现

- `community-web/site_app/writes.py`：独立站务可将成立决定的原扣分调整为不同的负整数；保留原始决定，账本追加差额，记录复核理由、人员、时间及一条本人通知。原处理人不可复核，版本、事务和请求标识保护重复提交；错误版本返回 422，已处理版本返回 409。
- 本人和有权限站务的私有风评增加 `effectivePointsDelta`，保留原 `pointsDelta`；调整不自动解除原发表限制，撤销只解除对应决定的限制。此处演示允许增加或减少扣分，不规定正式政策。
- 网站 `moderation.html` 和 `reputation.html` 提供调整入口与原值/新值；小程序 `pages/me/index.wxml`、Flutter `lib/read_path.dart` 展示本人调整后分值。旧响应缺少新字段时不猜测。
- `tests/test_appeal_adjustment.py` 覆盖本人可见、私密性、原处理人禁止、无效分值/版本、并发、账本、通知、保留限制、重试、表单，以及加重和减轻两种调整。移动端相应测试与跨端脚本覆盖同一结果。

## 验证

- 根目录 `. .\enter-community-env.ps1`；`community-web` 下 `uv run --locked pytest -q`：195 passed，依赖弃用警告 1；随后增加一项加重扣分用例，`uv run --locked pytest tests/test_appeal_adjustment.py -q`：18 passed。
- 小程序 `node --test --test-reporter=spec`：248 passed、1 skipped；`community-mobile/scripts/wechat-local-check.ps1`：17 WXML、2 WXSS、29 JavaScript，错误 0。微信 IDE 完整界面、真机与原生行为未验。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`；同一合成账号在三端读取原扣分 -3、复核后 -1，网站本人页面亦显示调整结果；两个依赖隔离 API 的 Flutter 联验分别通过。
- 独立 Chrome 与临时数据库：站务输入复核理由和 -1 后提交，切换合成本人账号看到净分 9、原分值、调整后分值及复核理由。控制台仅已有 `/favicon.ico` 404；未使用用户浏览器或真实账号。
- `community-mobile/app` 下 `flutter test --concurrency=1 --reporter expanded`：177 passed、2 个跨端联验项跳过；上述联合验收已实际执行这两项。`flutter analyze` 无问题，`flutter build apk --debug` 成功。`build/app/outputs/flutter-apk/app-debug.apk` SHA-256：`e76dc8f713da981e511a62cac924babd93a69ec196bdd4115f9388d8b5c847d2`。无 Android 实体设备，未做真机验收。

## 限制和交接

正式申诉处罚、是否允许加重、站务辖区和真实论坛权限需要负责人确定；本机规则不等同正式政策。小程序 GUI、移动真机和 Mac/iOS 尚待各自环境验证。修改后的项目文件及本记录需逐项同步独立 `community-local-baseline` 并验证哈希；原工程、快照及服务器检出不会自动同步，不推送或发布。
