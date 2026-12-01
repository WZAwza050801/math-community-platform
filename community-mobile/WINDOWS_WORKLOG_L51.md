# L51 本地站务举报与申诉

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22.23.2、Flutter 3.50.1 / Dart 3.14.0；全部处理为隔离合成数据。

## 修改

- 网站增加仅站务可访问的 `/staff/moderation`，列出待处理举报与待复核申诉，提供查看公开楼层、成立记分、关闭举报、维持或撤销申诉的页面。原处理人页面上的复核控件禁用，服务端仍独立强制检查；沿用事务、版本与请求标识防止重复处理。
- 新页面与表单分别进行身份/站务角色、会话 CSRF 和整数输入检查；私有面板及其错误响应禁止缓存。无权用户不能读取私有队列，举报说明与理由通过模板转义。页面明确指出当前演示没有自动发帖限制。
- 修复原申诉复核理由只验证不保存：在同一事务保存复核理由与时间；本人及有权限站务的私有风评接口返回 `reviewReason` / `reviewedAt`，网站、小程序和 Flutter 本人页面可显示理由。旧库启动时按列检查、幂等添加可空字段；历史上未保存的理由保持空白。
- 修改 `community-web/site_app/writes.py`、`site_app/db.py`、`templates/base.html`、`staff.html`、`moderation.html`、`reputation.html`、`tests/test_html_flow.py`；`community-mobile/contracts/README.md`、`miniprogram/pages/me/index.wxml`、`miniprogram/test/me_session.test.js`、`app/lib/read_path.dart`、`app/test/widget_test.dart` 及本记录；根车道和进度总表已更新。

## 验收

- 根目录 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：**50 passed**，一条既有 Starlette 弃用提示。新回归先在旧实现失败，覆盖普通用户越权、CSRF、输入与转义、处理/复核并发和重试、关闭举报不扣分、另一项风评不被误撤、理由隐私和旧库重复升级。原处理人直接请求复核被拒；并发决定仅一项成功，撤销只产生一笔冲销。
- 小程序 `node --test`：**89 passed、1 skipped**，16 WXML / 22 JavaScript 检查通过；测试本人数据跨账号隔离与复核理由传递。App `flutter analyze` 无问题，`flutter test --concurrency=1`：**56 passed、1 skipped**，控件测试覆盖本人复核理由显示。微信 IDE / 真机以及本轮 Android 设备 UI 均未验。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，常规测试跳过的联合项单独通过，Q-A 仍待核验。Android 按 App README 的 Flutter/Pub 镜像执行 `gradlew.bat assembleDebug --init-script gradle-mirrors.init.gradle` 及模拟器 origin 参数：**BUILD SUCCESSFUL**；APK 196,951,826 字节，SHA-256 `01ACF387178E93EDAD3E9A98CE222354596F3BB20CB276D5E024562EC8112C6B`。
- 独立 Chromium 和独立临时 SQLite 实际完成：会员举报 102#2 → S1 确认成立 → 当事人申诉 → S1 控件禁用 → S2 撤销 → 当事人看到净分恢复与复核理由。浏览器及独立网站已关闭；已有 favicon 404。后续对非法数字和旧演示模板兼容的收紧由网站测试覆盖。
- 用户原有 `127.0.0.1:8000` 演示进程未重启；旧进程不会显示新站务入口，重新启动后会升级该演示库并加载新功能。重新启动时应先核对用户是否仍在使用。

## 限制与后续

- 目前站务是全局角色，没有论坛辖区/分类授权；未接真实 Discourse、邮件或正式服务器。发帖限制字段尚未执行，申诉仅支持维持/撤销，尚无改分和完整限制重算；不能把演示面板当作正式站务系统。
- 网页举报提交后仍直接返回账号页，缺少明确的本人受理回执；应继续完善。历史复核理由从未保存，无法追溯补造。实体 Android、Mac/iOS 及微信真机仍待验。

## 同步

上述源码、测试和记录逐项核对后同步至独立 `community-local-baseline`，提交号见 L51 车道。原工程、本地快照和服务器检出不自动同步；未推送或修改服务器及正式研究库。
