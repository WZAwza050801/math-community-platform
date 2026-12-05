# L184-HS：前端写作样品、点击修复与小程序失权清理

2026-12-01。按用户恢复开发、并行推进且优先明日样品的要求，A 独占点击修复与专项测试，B 独占混排浏览器验收，C 独占两张小程序阅读页及对应赞同断言，主线程集成模板、局部样式、独立样品和四份台账。本批没有部署；未修改 L188 数据、稿件、意见、release、备份或 `data/l188-internal-qa`，未推进暂停的 Flutter App 或 v7。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| HS-01 原生提交点击 | 草稿区变化不使按钮移出指针；保留校验、保存及拦截 | 修复前新旧布局×两宽度×主题/回复/引用 12/12 失败且 0 POST；修复后同矩阵 12/12 通过，另 10 项保护与 2 项指针/样式通过，共 24 passed | Chrome 合成页面，真实模板片段/CSS/脚本，独立存储与随机回环端口，无应用数据库 | [修复前](editor-hs-click-before.json)、[修复后](editor-hs-click-after.json)、[专项测试](../../tests/test_editor_click_hs.py) | touch/pen 为合成 PointerEvent；真实触屏、其他浏览器和其他模块引发的布局变化待验 |
| HS-02 混排编辑发表 | 中文、公式、表情、附件同帖，编辑/预览/恢复/原生提交及普通和引用回复 | 1100/390 各 15/15，共 30/30；源码前后摘要相同；POST 与 API 原文逐字一致；2 主题、6 楼、2 附件共 112 字节，库完整性 ok，验收服务停止且临时库删除 | Windows、项目 Python 3.12.13、Chrome 158.0.8127.37，临时合成 SQLite，最终 drafts12 | [最终结果](editor-hs-mixed-db9578cc-result.json)、[启动脚本](editor-hs-mixed-run.py)、[浏览器脚本](editor-hs-mixed-browser.py) | DOM 选区及合成 composition 不替代真实 OS 中文输入法；非实体手机、正式身份或活动 v6 |
| HS-03 网页相关回归 | 检查格式、表情、媒体、预览位置、普通回复、上传和权限 | 95 passed，1 条 Starlette/httpx 弃用警告，退出 0 | Windows、项目 Python 3.12.13、pytest，临时测试数据 | 本回执下方精确命令及输出 | 非全站冻结回归，不覆盖已中断的 HQ，不证明 W7 安全回退 |
| HS-04 小程序旧内容清理 | 换号/来源变化、离页及相关 401/403 后清空，旧异步响应不回填，正常返回重读 | 72/72 既有测试和 11/11 新探针；observedDefects=0；失权后正文/公式/附件 0/0/0，正常重读恢复 1/2/1；下载 403 删除合成临时文件 | Node 22.23.2，合成 wx 回调，无网络或微信 IDE | [修复前](editor-hs-mini-result.json)、[最终结果](editor-hs-mini-verified.json)、[检查脚本](editor-hs-mini-check.cjs) | 原生 WXML/WXSS、长标题/LaTeX、剪贴板、PDF/DOCX 预览、B站回退、正式域名与真机待验 |
| HS-05 可重启样品 | 独立回环、合成作者入口、新临时库及正常停止清理 | 连续两轮健康/入口/正常停止处理通过，各临时目录删除，重新启动使用不同目录；固定入口已打开并进入编辑器 | `http://127.0.0.7:18973/hs-demo`，独立临时 SQLite；Uvicorn 正常 SIGINT 处理路径；主线程内置浏览器 390px | [生命周期结果](editor-hs-lifecycle-result.json)、[检查脚本](editor-hs-lifecycle-check.py)、[启动器](editor-hs-demo.cmd)、[样品脚本](editor-hs-demo.py) | 未实际按 OS 控制台 Ctrl+C；强制结束可能遗留临时文件；浏览器本机草稿另行保留；进程持续性不保证 |
| HS-06 旧入口只读核对 | 不变更活动演示或凭据，区分版本与在线状态 | v6 的 504 个代码文件与冻结清单一致；健康请求两次连接拒绝 WinError 10061，未恢复服务 | 原 v6 本机目录、指定证书校验 HTTPS；只读代码与健康请求，未登录 | [只读结果](editor-hs-v6-check.json) | 当前不能宣称旧入口在线或完成兼容写入验收；按既有 v6 车道另行恢复 |

点击问题来自提交按钮上方的草稿区：按下后失焦保存与延迟副本提示使其增高，松开时命中 FORM/DIV。修复仅在主指针按下提交按钮期间固定该区域几何，click 目标确定后通过微任务恢复原内联样式；无 click 的 pointerup/cancel 与失焦保留清理。204 留页、必填校验、上传拦截、未插入公式、存储错误、键盘与多表单隔离均在专项内。不调用 `form.submit()`，集成提交不使用键盘回退。脚本 SHA-256 为 `c1ae32a8754b818c28fb52832da4748d821b09d8b308c36021f0a834e3f7d034`，模板缓存号 `l184-drafts12`。

发主题和回复新增局部 `editor-workspace.css`：约束编辑区宽度、正文高度、草稿块及提交区，390px 提交按钮铺满并保持约 44px 高。集成检查两宽度根页面无横向溢出；主线程另有 DOM 几何检查。14 张最终截图的完整路径见结果 JSON，例如 [1100 预览](editor-hs-mixed-db9578cc-1100-preview.png)、[390 发表](editor-hs-mixed-db9578cc-390-published.png)、[390 引用回复](editor-hs-mixed-db9578cc-390-quoted-reply.png)。当前模型工具未提供图像内容，主线程未据此作视觉审美评定。

混排验收覆盖选区加粗、工具栏撤销重做、中间光标插入公式与表情、56 字节 TEX 真实上传和下载、上传 503 后重试、预览 503 后保留正文、整篇预览返回、精确草稿重载、提交 503 后待确认草稿恢复、真实主题/普通回复/引用回复及回原楼。原生表单有 4 处 LF→CRLF，逐字比较以实际 POST 为准；此前不归一的断言及运行中源码变化均使旧验收轮失败，只有最终 `db9578cc` 轮用于通过结论。单件 20 MB 为当前需求和 UI，56 字节 TEX 样例不证明全部格式、20 MB 边界、B站或 PDF 原生体验已全部通过。

样品使用方式：在本机运行 `editor-hs-demo.cmd`，打开 [样品入口](http://127.0.0.7:18973/hs-demo)，选择合成作者进入。若端口占用，先核对归属，不替换别的服务；可用项目 Python 执行 `editor-hs-demo.py --port <空闲端口>`。旧 HS 临时入口曾使用 v7 预留的 `127.0.0.6:18971`，已停止旧 HS 进程并仅删除经核对的旧合成临时目录；v7 实例未创建或启动。当前地址避免该预留冲突。正常在启动窗口 Ctrl+C 停止；重新启动不保留临时帖子、附件或会话，浏览器草稿须另外核对。

复跑命令（工作目录 `community-web`，Git Bash）：

```bash
HS_CLICK_EVIDENCE='D:/数学研究平台开发/community-web/docs/tuesday-demo/editor-hs-click-after.json' PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -X utf8 -m pytest tests/test_editor_click_hs.py -q --tb=short -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 .venv/Scripts/python.exe -B docs/tuesday-demo/editor-hs-mixed-run.py
.venv/Scripts/python.exe -X utf8 -m pytest -q tests/test_editor_formatting.py tests/test_editor_emoji.py tests/test_editor_media.py tests/test_editor_preview_position.py tests/test_plain_reply_editor.py tests/test_file_uploads.py tests/test_reply_visible.py
C:/DevToolchain/Node22/node.exe docs/tuesday-demo/editor-hs-mini-check.cjs --verify
.venv/Scripts/python.exe -X utf8 docs/tuesday-demo/editor-hs-lifecycle-check.py
```

网页相关回归实际汇总：`95 passed, 1 warning in 114.45s`；警告为 `Using httpx with starlette.testclient is deprecated; install httpx2 instead`。本批未更改依赖锁。目标源码 `git diff --check` 退出 0，仅 Git 的 LF→CRLF 提示。

A0 对象/字段授权仍未完成，W7 安全回退仍未通过；HQ 中断的全量结果仍不能算通过。真实 OIDC、正式 HTTPS、微信配置与实体设备、真实 OS 中文输入法、同条件且已登录的 CC98 对照仍为外部条件。现有草稿、权限、CSRF、请求幂等及版本绑定规则继续适用；本批不替代完整平台验收。
