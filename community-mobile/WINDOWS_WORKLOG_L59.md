# L59 新闻公开状态一致性

日期：2026-11-26。Windows、Python 3.12 / uv、Node 22、Flutter 3.50.1；仅隔离 SQLite 和合成账号。

## 修改

- `community-web/site_app/read_api.py`：首页新闻排除来源名称或地址为空的报道；搜索每次读取结果时重新核对当前公开状态，包括旧游标和陈旧索引，不再返回无法打开的报道摘要。
- `community-web/site_app/db.py`、`writes.py`：搜索建索引采用同样的公开条件；编辑报道时重建索引，来源恢复或内容更改后可以按当前内容检索。当前实现对每次新闻编辑重建整个索引，尚未验证大量真实数据下的性能。
- `community-web/tests/test_read_path.py`：覆盖空字符串和空值来源、首页/列表/详情/搜索、旧游标及索引尚未更新、恢复来源后的新内容搜索；`community-mobile/contracts/README.md` 记录共用规则。根车道和进度表记录。

## 验收与限制

- 在工作区加载 `. .\enter-community-env.ps1`；网站 `uv run --locked pytest -q`：**85 passed**，1 条既有 Starlette 弃用提示。专项测试修复前分别复现空字符串来源仍出现在首页、空值来源仍出现在旧搜索结果，修复后通过。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，隔离三端同账号、楼层、问题、来源及证据撤回前后状态一致。本轮未改移动端，Flutter / 小程序全量和 Android 构建沿用 L57。
- 此次验证新闻状态和本地索引，不等于已完成 W22 所有论坛权限变化、缓存及真实服务失效验收。外部来源实时可达性未检查。用户原 8000 演示服务未重启，需方便时重启加载新版后端。
- 项目文件逐项核对并同步独立本地 Git 基线，提交号见车道；未推送、发布或更改服务器和正式研究库。
