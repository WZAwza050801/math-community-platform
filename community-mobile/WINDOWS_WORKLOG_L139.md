# L139 Flutter 专题返回定位

2026-11-27，Windows；Flutter 3.50.1 / Dart 3.14.0、Node 22.23.2、Python 3.12 / uv。仅使用隔离测试数据及 8999 本机合成演示；没有上传、发布或修改服务器研究库。

## 修改

- `app/lib/read_path.dart`：打开专题讨论前记录首个可见讨论编号，返回时按同一专题、排序和数据来源重读最多此前加载的页数，再定位已核验的讨论。重读后使用最新返回的置顶项；结果撤下、置顶变动、排序或服务切换、迟到响应、分页失效与普通网络故障分别处理。定位失败会提示，不将另一条讨论冒认为原位置。
- 新增 `app/test/community_position_test.dart`；更新 App 与小程序 README、Mac 交接和验收记录。本轮只覆盖从专题讨论返回，不承诺前后台切换或应用重启后的列表定位。

## 验证与限制

- `flutter --no-version-check test --no-pub test/community_position_test.dart test/community_navigation_test.dart --concurrency=1 --reporter expanded`：29 passed，覆盖跨页重排、置顶变化、讨论撤下、临时故障、快照失效、旧排序请求、服务切换与最新排序分页。`flutter --no-version-check analyze --no-pub` 无问题；`flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：242 passed、2 项联合验收按设计跳过并另跑通过。
- `flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8999` 成功，新包 `app/build/app/outputs/flutter-apk/app-demo-8999-l139-debug.apk` 大小 226571971 字节，SHA-256 `EF62ACD5A5F4D3EABB04CBD021AB1AA72D6DA1E65B7EDBA1965CCCA2A6F0F1C1`；原 `app-debug.apk` 已从备份恢复并校验。
- Android 35 `app01-poc` 以只读无快照叠加层临时缩短屏幕，实际进入数论专题、滚动、打开“另一则零点笔记”、返回；此前首个可见讨论“紧性假设是否还能省去”仍位于列表顶部。核对归属后已关闭模拟器。演示数据不足一页，跨页重排由 Flutter 测试验证；Android 实体机未验。
- `node community-mobile/scripts/joint_acceptance.mjs`：隔离合成数据库 `ok: true`，两项 Flutter 联验通过，同一账号、讨论 102#3、问题 Q-A 和来源一致；总体证据撤回后 Q-A 保持 `pending_verification`。小程序代码未改，沿用 L138 的全量 348 passed / 1 skipped；微信自动返回异常与真机验收仍待处理。

## 版本

原目录、独立本地 Git 快照及服务器检出不会自动同步；本轮快照号见根目录车道与进度表。APK 和演示数据库不进入快照。Mac/iOS、实体 Android、微信真机及正式凭据需按各自交接验收。
