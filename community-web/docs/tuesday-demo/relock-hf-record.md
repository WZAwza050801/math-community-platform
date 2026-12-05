# L184-HF v6 回复可见撤权联验

2026-12-01。仅读 `_scratch/l184-web-frozen-v6/community-web` 冻结代码，在 pytest 临时目录创建合成 SQLite；使用 Python 3.12.13、站点 TestClient 和合成账号，不连接活动演示或真实研究库。本次不修改应用、编辑器、移动端或部署文件。

| 任务编号 | 完成条件 | 实际结果 | 验证环境 | 证据链接 | 剩余工作或外部条件 |
| --- | --- | --- | --- | --- | --- |
| W3/W7-回复可见重锁 | 未回复及待审回复不得解锁；审核公开后解锁，唯一公开回复撤下后重新上锁，恢复后重判 | 独立专项 1 passed：读者待审不解锁，非站务审核与撤下均 403；站务 API 依次批准、撤下、恢复，读者依次解锁、重锁、再解锁；访客始终被锁，原作者与站务在撤楼后仍可读 | Windows、v6 冻结代码、Python 3.12.13、TestClient、新建合成 SQLite | [测试脚本](relock-hf-test.py)、[组合日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/f155c364ed9a040226db7c46fdca9096/output.log) | 未在活动演示或浏览器执行；测试夹具调整原楼作者、受限正文和附件，不等于实际投稿及上传链路；真实身份、真机和跨服务缓存待验 |
| W3/W7-泄漏面 | 锁定时正文、源码、系统引用与附件不泄漏；搜索过滤过期索引 | 逐阶段核对 API 楼层源码与块、讨论 HTML、跨主题系统引用摘录及附件元数据和字节；读者撤楼后均重新受限，附件返回 404；原始搜索索引人工注入秘密后结果不返回目标主题或秘密，搜索响应的 `query` 正常回显用户输入 | 同上；正文及附件为合成夹具 | [测试脚本](relock-hf-test.py) | 搜索以公开内容为准，即使作者和已解锁读者也不通过秘密关键词检索；搜索索引可能在状态变更时被更新，过期索引注入仅发生于初始状态。引用表单仅取首段公开文字，正向摘录核验使用系统引用 API |
| W3/W7-相关回归 | 冻结版本受限阅读、待审、撤帖及资格缓存专项 | 四个既有测试文件与新增专项组合 65 passed / 1 warning；其中既有用例验证主题撤下后详情、附件和搜索隐藏及恢复 | 同上 | [组合日志](file:///C:/Users/31168/AppData/Roaming/Trae/ModularData/ai-agent/command-execution/f155c364ed9a040226db7c46fdca9096/output.log)、[冻结受限测试](../../../_scratch/l184-web-frozen-v6/community-web/tests/test_reply_visible.py)、[冻结撤下测试](../../../_scratch/l184-web-frozen-v6/community-web/tests/test_moderation_withdrawal.py) | 不能据此认定当前工作区、真实历史帖、活动站或生产环境通过 |

初次运行误把搜索响应回显的查询词当成泄漏；修正为检查 `items`。第二次误要求引用表单一定显示受限段；该表单实际只摘取第一段，修正后保留未授权不泄漏断言，并用跨主题系统引用验证有权限摘录。最终专项为 1 passed，1 条现有依赖弃用警告。浏览器已接收的数据不能靠后续撤权收回。

测试脚本 SHA-256：`DD5B9376706C7293BB0E00023F87943443D73C89859A03D0386412111813569B`。测试前后关键冻结文件摘要一致：`reply_visibility.py` `559AC3794427706A782047309ED257329421B0CBB67123D30F0BD3DFB4E5E391`；`writes.py` `B3499F48F8537F56F58AD88087F6F244E2C642ED7DF0ADAF3F92B61A79A75A36`；`read_api.py` `7474981B7DDD68095402F60C522B21063F264F03ED02E3BCD648A55D12C78820`。这些不是整份快照或活动进程的摘要。
