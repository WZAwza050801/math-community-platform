# L137 Flutter 搜索返回定位与分页失效

2026-11-27，Windows；Flutter 3.50.1 / Dart 3.14.0、Node 22.23.2、Python 3.12 / uv、微信开发者工具 Nightly 2.01.2601082 游客模式。仅使用隔离合成数据与 8999 本机演示；没有上传、发布或修改服务器研究库。

## 修改

- `app/lib/read_path.dart`：从搜索结果进入内容时记录首个可见结果的类型、编号及位置。返回后重新读取最多此前加载过的页数，再按结果身份定位；顺序变化、撤下、跨服务切换、迟到请求、重读失败及无法定位均有保护或提示。此记录只覆盖打开结果后返回，不承诺前后台切换或重启后恢复位置。
- 小程序 `miniprogram/pages/search/index.js` 与 Flutter 搜索：搜索分页快照失效时取消不可重试的游标并提示重新搜索；普通网络故障保留已核验结果并允许重试。更新两端搜索测试、README、Mac 交接及本日志。

## 验证及限制

- `flutter test --no-pub test/search_position_test.dart test/search_scope_test.dart --concurrency=1 --reporter expanded`：12 passed；覆盖跨页重排、撤下、分页故障、范围和服务切换、取消后的旧请求及分页失效。`flutter analyze --no-pub` 无问题；最终源码 `flutter test --no-pub --concurrency=1 --reporter expanded`：234 passed、2 项联合验收按设计跳过并另跑通过。
- 小程序 `node --test test/search_page.test.js`：17 passed；`node --test test/*.test.js`：339 passed、1 skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JavaScript，错误 0。开发者工具重新编译时观察到进程替换与两条新闻，但日志记录 10 条错误、脚本非零，不能当作完整无错误验收。
- 首次 Android 构建与其他 Flutter 命令同时启动时工具缓存文件被占用而失败；核对缓存可用、错开启动后构建成功，原 `app-debug.apk` 从备份恢复并校验。最终包 `app/build/app/outputs/flutter-apk/app-demo-8999-l137-final-debug.apk` 大小 226563303 字节，SHA-256 `1925B1BA8796B4476AB69EBAB7902F1BA33BD77B8EB5D0AF196D3338A44413EB`。
- 初版与最终包均在只读 Android 35 `app01-poc` 模拟器临时缩短屏幕后，实际搜索 `1`、滚动、进入讨论 108、返回，之前首个可见结果“学院简讯”仍在并位于结果顶部；核对归属后关闭模拟器。演示数据不足一页，跨页重排由 Flutter 测试覆盖，实体 Android 未验。
- 最终源码的 `node community-mobile/scripts/joint_acceptance.mjs` 使用隔离合成数据库返回 `ok: true`，两项 Flutter 联验通过；同一账号、讨论 102#3、问题 Q-A 与来源一致，总体证据撤回后 Q-A 保持 `pending_verification`。微信自动返回异常、专题列表定位、实体 Android、微信真机以及 Mac/iOS 仍待处理。

## 版本

原工作目录、独立本地 Git 快照及服务器检出不会自动同步。本轮快照号见根目录车道与进度表；APK 和演示数据库不进入快照。
