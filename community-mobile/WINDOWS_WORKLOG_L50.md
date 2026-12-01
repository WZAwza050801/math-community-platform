# L50 跨端搜索结果与分页

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0；仅使用合成夹具和隔离数据库。

## 修改

- 网站搜索的新闻结果新增 `slug`，保留原内部 `id`；两者不要求相同。讨论搜索的 `id` 保持十进制字符串，移动端安全转换后再打开对应楼层。旧网站没有 `slug` 时，移动端从公开新闻 URL 的路径提取，不用内部编号猜测。
- 小程序与 Flutter 接通新闻、讨论和问题结果；支持后续页、重复结果去重、分页失败重试。修改输入或发起新搜索会使旧请求失效，返回结果页时重新核查公开内容；空页面仍有后续游标时提示继续加载，不误称全部无结果。
- 修改网站 `site_app/read_api.py`、`tests/test_read_path.py`；`community-mobile/contracts/README.md`、`contracts/v1/demo.json`、`miniprogram/fixtures/demo.json`、`app/assets/demo.json`；小程序 `pages/search/index.js`、`index.wxml`、`utils/read_model.js`、`test/search_page.test.js`、`test/read_model.test.js`；App `lib/read_path.dart`、`test/widget_test.dart` 及本记录。根车道和进度总表同步更新。

## 验收

- 根目录 `. .\enter-community-env.ps1`。网站 `uv run --locked pytest -q`：**45 passed**，有既有 Starlette 弃用提示。新增测试先在旧代码失败，验证新闻地址与内部编号不同，以及搜索快照中的新闻撤下后该页为空但可以继续读取下一页。
- 小程序目录 `node --test`：**89 passed、1 skipped**；`community-mobile/scripts/wechat-local-check.ps1`：16 WXML、22 JavaScript 检查通过。页面测试覆盖不同新闻地址、字符串讨论编号、旧接口、分页、失败重试、空页继续、返回重查及请求乱序；另连接独立本地网站，实际以不同的新闻 slug 和讨论字符串 ID 验证跳转。尚未在微信 IDE 或真机操作搜索页面。
- App `flutter analyze` 无问题，`flutter test --concurrency=1`：**55 passed、1 skipped**；覆盖新闻、讨论、问题、分页、旧接口、返回重查、空页继续和搜索请求乱序。常规联验项由 `node community-mobile/scripts/joint_acceptance.mjs` 单独运行，结果 `ok: true`，Q-A 仍待核验。
- 用两个独立临时库执行 `uv run --locked python -m site_app.export_contract`；三份夹具 SHA-256 均为 `79EEB9470438A0DFFD19ED3F566279102A56EFB2350C75F83B204C1A8C3E713D`，两次一致。与上一版相比，搜索夹具仅新增新闻 `slug`。
- 按 App README 设置 Flutter/Pub 镜像，执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle` 和模拟器 origin 参数：**BUILD SUCCESSFUL**；最终 APK 196,951,826 字节，SHA-256 `B3C7FA02456EAA21E33C311FBD12AB6899E7F049B5E6C5133A4F09A9DB35ED64`。
- Android 35 `app01-poc` 安装最终 APK，只读连接仍在运行的旧版本地合成演示站，搜索 `Number`、打开新闻并返回；日志确认返回时再次搜索。旧接口没有 `slug`，本次也实际覆盖了 URL 路径兼容。独立 AVD 已关闭，演示服务保留；其新增服务端 `slug` 需重启后生效。实体 Android、微信 IDE/真机和 Mac/iOS 未验。

## 同步

上述文件逐项核对后同步独立本地 Git 快照，提交号见 L50 车道。原工程、快照和服务器检出不自动同步；未推送或修改服务器及正式研究库。
