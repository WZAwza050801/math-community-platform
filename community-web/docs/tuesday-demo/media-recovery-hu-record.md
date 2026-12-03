# L184-HU：PDF 翻页失败恢复（2026-12-01）

本批修复当前工作区 PDF 预览的目标页丢失：第 1 页成功后，第 2 页失败，再点“重试”或触发焦点重核，原实现会重新渲染第 1 页。新增 `requestedPage` 保存通过渲染入口检查的目标页，重试、焦点重核及取消后排队刷新均沿用该目标；`currentPage` 仍表示最后成功页。权限请求、generation 失效检查、清空画布和文字层的逻辑保留。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
|---|---|---|---|---|---|
| HU-01 翻页失败目标 | 失败后重试同一目标页，恢复后可继续翻页 | 修复前 1100/390 的重试和焦点恢复共 4 failed，均期望第 2 页却停在第 1 页；修复后矩阵 24 passed，覆盖下一页/上一页、503/403/画布异常、重试/焦点恢复 | Windows、本机 Chrome 无头、Python 3.13、随机回环端口；真实模板、CSS、仓库 PDF.js 与临时生成的三页 PDF | [修复前](media-recovery-hu-before.log)、[修复后](media-recovery-hu-after.log)、[事件结果及源码摘要](media-recovery-hu-result.json)、[测试](../../tests/test_media_recovery_hu.py) | HTTP 状态及画布异常由测试注入；非真实网络、损坏 PDF、实体手机或全格式验收 |
| HU-02 权限与在途响应 | 恢复仍重新核权；拒绝时不显示画布/文字；旧响应不回填 | 上述 24 项包含 403 持续拒绝再恢复，以及失败后画布/文字清空；另 2 passed：第 2 页权限响应暂停期间合成 focus，清空显示后释放旧响应，generation 拒绝旧结果，重新核权后显示第 2 页。合计 **26 passed，50.78 秒** | 两种模拟视口 1100/390，独立浏览器上下文；无应用数据库，阻断全部外部请求；迟到响应由 fetch 包装器人工持有 | [浏览器结果](media-recovery-hu-result.json)、[完整输出](media-recovery-hu-after.log) | 合成 focus 并非真实切后台、换号、撤权推送或浏览器生命周期全面复验；持有的是已收到的 200 Response，释放后才发起新核权，不证明旧失败响应在新页面成功后迟到的并发序列；不能撤销已交付字节 |
| HU-03 相关检查 | PDF 服务端权限与媒体已有测试保持通过，脚本语法正确 | `test_pdf_preview.py` 与 `test_editor_media.py` **20 passed / 1 warning，14.07 秒**；Node 语法检查通过 | Python 3.12.13、临时合成 SQLite/TestClient；该组合在产品修复前并行运行，后端源码未改；Node 22.23.2 | [相关输出](media-recovery-hu-related.log) | 警告是既有 Starlette/httpx TestClient 弃用提示；本批未重新执行 HT 74 项、HQ 全量或 B 站实播 |

第一次复现运行是 **2 failed / 10 deselected，24.74 秒**，原因是测试使用 `canvas` 选择器，同时匹配预览画布与 PDF.js 内部画布，尚不能证明产品缺陷；改为 `[data-pdf-canvas]` 后才取得上述 4 个错页失败。[首轮测试输出](media-recovery-hu-harness.log) 保留，随后测试关闭无关 pytest 插件自动加载。环境检查的首个 `python -I` 未加载用户目录的 Playwright；使用已安装的用户包运行浏览器测试，未安装或修改依赖。

复现命令（修复前；`retry` 同时匹配函数名，实际选中重试及焦点共 4 项）：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 C:/Python313/python.exe -B -X utf8 -m pytest -q --tb=short -p no:cacheprovider --rootdir=community-web community-web/tests/test_media_recovery_hu.py -k 'permission_503 and next and retry'
```

最终浏览器命令：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HU_MEDIA_EVIDENCE=community-web/docs/tuesday-demo/media-recovery-hu-result.json C:/Python313/python.exe -B -X utf8 -m pytest -q --tb=short -p no:cacheprovider --rootdir=community-web community-web/tests/test_media_recovery_hu.py
```

相关组合命令：

```bash
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 community-web/.venv/Scripts/python.exe -B -X utf8 -m pytest -q --tb=short -p no:cacheprovider --rootdir=community-web community-web/tests/test_pdf_preview.py community-web/tests/test_editor_media.py
C:/DevToolchain/Node22/node.exe --check community-web/site_app/static/pdf-preview.js
```

只读代理发现缺口并复核目标页与焦点刷新关系，主线程复现、修复和执行验证。结果文件记录 26 项且源码 SHA-256 与最终工作区一致。本批没有部署、提交或推送；HS 样品 `127.0.0.7:18973` 保留，未重新检查其健康，未重启旧 v6、未启动 v7/App，未读取凭据或真实数据，未修改 L188 受限资料。完整 A0/W7、真实身份/IME/微信与实体设备、数学复制顺序、屏幕阅读器、全部格式和正式环境仍待完成，任务卡不因本批局部修复改为整体完成。
