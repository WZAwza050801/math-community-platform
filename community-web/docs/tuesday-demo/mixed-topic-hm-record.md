# L184-HM：混排主题与治理联验

2026-12-01。仅读 `_scratch/l184-web-frozen-v6/community-web` 代码，用 pytest 临时目录创建合成 SQLite；TestClient 走 v6 真实 API，以三个合成账号分别投稿、回复和审核。未连接活动演示、真实数据或暂停的移动端，也没有修改编辑器。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W3/A2-混排主题 | 同一主题保留中文、公式、表情和附件，待审不可公开 | 实际暂存合成 TEX，主题 API 投稿并重复提交仅返回同一结果；待审详情和附件 404，标题搜索不命中；站务批准后源码、公式块、表情 ID、附件及 HTML 输出存在，附件字节一致 | Windows、Python 3.12.13、FastAPI 0.165.0、Starlette 1.10.0、httpx 0.28.1、pytest 9.2.0；v6 冻结代码、临时 SQLite、TestClient | [专项测试](mixed-topic-hm-test.py)、[通过日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/5df241343a5b1f7b69d94e2dbcd1d7c7/output.log) | 非浏览器编辑器、预览、实际 KaTeX 排版或真机；仅一个合成 TEX，未覆盖真实 DOCX/PDF、断网及 20 MB 边界 |
| W4–W6/A2-引用与动态 | 待审引用经审核后回原楼，通知、关注收藏与动态按账号隔离且重复写入幂等 | 同主题引用待审不可公开；站务批准后 API 引用指向首楼；重复投稿和审核不重复创建，原作者得到一条通知，他人标记已读 404、本人重复标记成功；读者重复关注及收藏各一条，本人收藏不出现在作者账号；收藏动态的最近活动时间在模拟审核时钟推进后变化 | 同上；测试在回复审核前将 `_activity_stamp` 注入为 `2099-01-01T00:00:00Z`，不是对真实时间或活动演示的测量 | [专项测试](mixed-topic-hm-test.py)、[既有浏览器联验](../worklog/l184/journey-results.md) | 仅 API 投影，未执行浏览器回跳、跨标签换号、断网重试或实际时间推进；活动 v6 默认演示时钟冻结问题见既有浏览器联验 |
| W7/A2-撤下恢复 | 无权限者不能处理，撤下后详情、附件、搜索、动态和通知隐藏，恢复后内容可读 | 普通读者操作站务接口 403；站务撤主题后详情及附件 404，搜索、收藏动态和通知隐藏；恢复后正文、公式块、表情、附件与标题搜索恢复 | 同上 | [专项测试](mixed-topic-hm-test.py) | 不代表安全回退、回复后可见重锁、真实身份或跨服务缓存；恢复后其他通知状态和旧客户端未在本项核验 |

最终专项 **1 passed / 1 warning**；与附件、主题分类、通知、站务撤下、关注动态、收藏写入及关注测试的组合 **82 passed / 1 warning**，见 [组合日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/833110171b4046ab3bf9bd1181d5c9e4/output.log)。提示为现有 Starlette/httpx 弃用警告。扩展专项首次误以为收藏动态含 `replyCount`，导致测试 `KeyError`，检查实际接口后改为断言 `lastPublicActivityAt`，见 [失败日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/f353cbb583e5dfd3cc09139c31e5bc96/output.log)。控制时间是测试替身，不说明默认演示时钟已修复。

复测命令，在冻结 v6 目录执行：

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH='D:\数学研究平台开发\_scratch\l184-web-frozen-v6\community-web'
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q "D:\数学研究平台开发\community-web\docs\tuesday-demo\mixed-topic-hm-test.py"
```

SHA-256：测试 `DFB090945AB59DEF636B09D827BEF0F24AB9A3C56764B1BD90F567D4E2027261`；冻结 `writes.py` `B3499F48F8537F56F58AD88087F6F244E2C642ED7DF0ADAF3F92B61A79A75A36`、`read_api.py` `7474981B7DDD68095402F60C522B21063F264F03ED02E3BCD648A55D12C78820`、`textutil.py` `251213081222B30ACB6F815F5BCFA0BD7C6B93903B460FEEAF884984D36FDF53`、`db.py` `D97A5F5E92422057166AA81D61C2033AA4B3CF95036D24BFDE34183452A60DFD`。这些只是相关文件摘要，不证明整份冻结代码未变化或当前活动进程的内容。
