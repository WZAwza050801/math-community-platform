# L167：作者更正公开楼层（2026-11-28）

## 完成内容

- 网站作者可从自己的公开楼层进入更正页，填写正文与理由；匿名或非作者不能提交。邮箱验证、发表限制、公开性、目标楼层版本及 Cookie CSRF 重新检查。请求标识重试返回原回执；更换内容或目标、版本冲突、已有待审更正均不会重复覆盖。会话改变时保留可复制正文与理由，不自动替换账号重试。
- 新增 `post_corrections` 保存待审、通过和退回记录；首楼按专题 `topic_premod`、回复按 `reply_premod` 决定即时公开或预审。待审时访客继续读原文；站务队列展示新正文和原楼入口，不能审核自己的更正，退回须理由。本人页面和 API 可查看处理状态、退回正文和理由；成功回执是历史结果，当前状态应查看本人记录。
- 通过时事务内保存旧版至 `post_versions`、递增正文版本、重建搜索索引；三端公开楼层显示更正次数。已有引用因原楼版本变化隐藏旧摘录；关联站内来源的档案编辑收到通知，受影响的总体核验自动回到待核验。未公开更正不会提前触发这些变化。原有楼层附件保持原样，不提供更正附件功能。
- 修改网站 `site_app/{db,read_api,writes,main}.py`、讨论/账号/站务及新增更正模板和 `tests/test_post_corrections.py`；小程序 `utils/read_model.js`、`pages/discussion/detail.wxml` 和相关测试；Flutter `lib/read_path.dart` 与 `test/quote_navigation_test.dart`；网站、小程序、App README、Mac 交接、共享契约和验收记录。

## 验证

- Windows；根目录 `. .\enter-community-env.ps1`，Python 3.12 / uv.lock、Node 22、Flutter 3.50.1 / pubspec.lock。网站最终全量 `uv run --locked pytest -q`：269 passed、1 条既有 Starlette 弃用警告；更正专项 11 passed，覆盖作者权限、双审核并发、撤下、主帖与回复不同预审设置、退回重投、引文和证据更新、CSRF 和换号保稿。最初测试因功能尚未实现失败；中途全量运行期间继续补测并修复通过审核理由未保存，随后基于最终源码再运行全量。
- 旧库复制后移除更正表，连续两次执行 `init_db`：既有楼层正文和版本不变，不推测历史更正，索引正确重建。
- 小程序 `node --test --test-reporter=spec community-mobile/miniprogram/test/*.test.js`：379 passed、1 skipped；`wechat-local-check.ps1`：17 WXML、2 WXSS、30 JS，错误 0。小程序新增更正次数仅做纯逻辑和模板检查，真实微信页面与手机待验。
- Flutter `flutter --no-version-check test --no-pub --concurrency=1 --reporter expanded`：271 passed、2 项联验跳过后单独通过；更正/引用专项 6 passed。`flutter --no-version-check analyze --no-pub` 与 Android 构建见后。
- `node community-mobile/scripts/joint_acceptance.mjs` 在独立合成库返回 `ok: true`，两项单独 Flutter 联验通过；它验证既有账号、讨论与档案路径，未验证新更正在三端真实设备上的同步。
- 独立服务 `127.0.0.1:18967`、合成库 `%TEMP%\math-community-l167.sqlite`，将合成 102#3 设置为作者本人并开启回复预审。独立无头 Chrome 实际完成作者登录、填写正文和理由、提交待审；匿名页仍为旧正文；站务登录审核通过；匿名页显示更正后正文及“已更正 1 次”；作者页面显示已发布，页面脚本错误 0。截图 `acceptance/L167/{author-pending,staff-pending,public-corrected}.png`。初次浏览器脚本因选择器同时匹配搜索和登录按钮而停止，调整后完整通过；服务验收后关闭，未触碰 8995/8996/8999。
- Android debug：`flutter --no-version-check analyze --no-pub` 无问题；`flutter --no-version-check build apk --debug --no-pub --dart-define=COMMUNITY_ORIGIN=http://10.0.2.2:8995` 成功。`app/build/app/outputs/flutter-apk/app-demo-8995-l167-debug.apk` SHA-256 `2F129033247A81D5D5E80727584B927817038C5E83090B44CC00CD85869A0805`；原 `app-debug.apk` 恢复并校验，新的包未安装，地址仅供模拟器。

## 限制与交接

- 小程序和 Flutter 本轮只读更正次数，没有新增更正提交/审核界面；下一步需实现隔离账号的草稿、换号保护、待确认请求恢复及状态回读。新更正 APK 未做设备安装或真机验收。
- 仅本机合成论坛实现；正式论坛及审核权限映射、邮件、账号限制同步待对应系统。公开页仅提示更正次数，不提供旧版本正文的公开浏览。对历史无版本记录的证据只提醒档案编辑、不会推测其原始版本；外部论坛必须在内容变更时递增版本并同步通知。已注销账号的待审更正不能通过，现有保留/清理政策待明确。
- 当前 8995 仍运行旧后台，须保存使用者工作后重启并迁移；旧代码可能显示新模板，但新入口用能力标记隐藏。真实微信 AppID/手机、Android 真机、Mac/iOS、正式部署待各自条件。本轮不重启旧服务、不上传或修改服务器。
- 原工程和本地 Git 快照不会自动同步；本轮修改、测试、文档和截图需核对后同步，APK 和临时库不纳入。快照号见根目录车道；临时库与 APK 备份按本机策略保留。
