# L166：问题档案的楼层证据版本（2026-11-28）

## 完成内容

- 对照 W20 和档案计划，发现旧逻辑在站内证据楼层仍公开时仅检查楼层存在，正文改变后，旧总体核验仍可能继续显示为有效。现在 `community-web/site_app/db.py` 新增独立的 `archive_event_floor_sources` 表，网站 `writes.py` 在同一事务为新档案事件绑定具体公开楼层和版本；`read_api.py` 读取时核对目标、公开状态及版本。事件历史、来源、范围和原核验状态保留；来源变更、不可用或历史未记录版本时，该证据不再支持总体结论，问题回到待核验。
- 站内楼层来源须使用具体相对地址，例如 `/discussions/102#post-3`（也支持 `postNumber` 参数）。未指定楼层、无效/不可公开目标、绝对讨论形态地址或历史无版本，不能作为有效总体依据；禁止完整网址绕过版本绑定。绝对外部地址若形如 `/discussions/...` 也会保守拒绝作为总体依据，普通外部来源的内容仍需人工核验。
- `site_app/templates/{problem,staff_problem}.html` 解释状态及录入方式；小程序 `utils/read_model.js`、`pages/problems/detail.wxml` 与 Flutter `lib/read_path.dart` 对来源变化、版本未记录和不可用显示提示。修改对应测试、网页及移动端 README、Mac 交接、共享契约、验收和总表。
- 旧数据库迁移只创建表，不推测历史记录的来源版本；旧站内证据保留但需重新审查，编辑可补录新事件，不会悄悄恢复旧决定。站内编辑事件的绑定保留在独立表，档案批次重新投影/回退不覆盖它；导入的未标明版本楼层事件不能支撑总体结论。

## 验证

- Windows，根目录 `. .\enter-community-env.ps1`，项目锁定 Python 3.12、uv.lock、Node 22、Flutter 3.50.1 和 pubspec.lock。网站 `uv run --locked pytest -q`：258 passed、1 条既有 Starlette 弃用警告；`tests/test_w08_archive.py tests/test_governance.py` 最终 55 passed，覆盖新旧证据、原楼变化、绝对地址、档案批次切换和回退。重投影测试初次错误地在未提交事务内回退，修正测试事务后通过。
- 隔离库复制成旧表结构并重复执行 `init_db` 两次：5 条事件保留、未猜测绑定、Q-A 待核验。
- 小程序 `node --test --test-reporter=spec community-mobile/miniprogram/test/*.test.js`：378 passed、1 skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。新提示仅逻辑和模板测试，本轮未在微信实际问题页或真机走查。
- Flutter `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：270 passed、2 联验用例跳过后单独通过；修改后的 widget 专项通过。`flutter --no-version-check analyze --no-pub` 无问题。
- `node community-mobile/scripts/joint_acceptance.mjs` 在独立合成库返回 `ok: true`；首先忘记加载环境导致找不到 `flutter.bat`，加载项目环境重跑成功。本轮联合脚本覆盖既有账号、问题、原楼及档案证据链，不等同新版本变化在三端真机实测。
- 使用隔离 `127.0.0.1:18966`、`%TEMP%\math-community-l166.sqlite` 和合成账号，创建 E4 站内楼层证据及 E5 总体核验，先为 `verified`，修改 102#3 并递增版本后变为 `pending_verification`、E4 `sourceVersionState=changed`。独立无头 Chrome 实测问题页提示、总体依据不可用，并实际点回更正后的 102#3；页面脚本异常 0。截图 `acceptance/L166/website-changed-evidence.png`。临时服务已关闭，8995/8996/8999 服务未动。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8995` 成功，`app/build/app/outputs/flutter-apk/app-demo-8995-l166-debug.apk` SHA-256 `418E16E9EA870970E0D7C169FEAA3FC23A7D3FFB2618239270284FD261FE74A2`。原 `app-debug.apk` 已恢复并校验；新包未安装，地址仅供 Android 模拟器。

## 限制与交接

- 作者公开楼层更正、权限、审核、可见历史和对应档案编辑通知仍待实现；当前变更的状态在读取时重新计算，直接修改楼层不会自动产生复核通知。外部论坛必须保证任何正文变化递增原楼版本并触发通知；也不能用未记录的旧来源版本作推测。
- 8995 仍运行更早后台，须保存用户工作后重启并迁移，移动客户端也须更新才有新提示；真实论坛、微信正式 AppID/真机、Android 真机、Mac/iOS 和正式发布另待条件。没有停止旧演示、上传或修改服务器。
- 原工程和独立本地 Git 快照不会自动同步；本轮相关源码、测试、文档与截图需逐项核对后同步，APK 和临时合成库不纳入；快照号见根目录车道。隔离临时库与原 APK 备份保留在系统临时目录，供后续清理。
