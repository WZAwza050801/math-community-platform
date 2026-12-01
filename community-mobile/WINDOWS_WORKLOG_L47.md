# L47 网站来源与原楼导航

日期：2026-11-26。Windows，Python 3.12 / uv、Node 22.23.2；隔离临时 SQLite 合成数据。

## 修改

- 网站讨论页每个公开楼层提供进入关联问题的入口，带上该楼层编号；问题页的站内来源和证据来源链接保留问题与有效来路。来源页根据实际引用确认返回的问题，并单独显示来源自身关联的问题，例如 Q-A 的特例证据来源本身关联 Q-B。
- 移除 `source-01` 固定指向 `102#3` 的演示代码。只有服务端当前仍确认问题与公开主题有关、目标楼层可见时才显示“返回讨论”；没有来路时显示实际公开关联，而非假装用户此前访问过。讨论链接带目标楼层参数，楼层后来撤下时会显示撤下状态。
- 来源引用未关联、来路无效、关联删除、楼层撤下时不生成错误的原楼链接。源页面兼容仍在运行的旧演示服务，避免更新模板时旧服务的来源链接消失；新导航逻辑需网站进程重新启动后生效。
- 修改 `community-web/site_app/main.py`、`site_app/templates/discussion.html`、`site_app/templates/problem.html`、`site_app/templates/source.html`、`tests/test_read_path.py`、`community-mobile/scripts/joint_acceptance.mjs` 和本记录；根车道与进度总表同步更新。

## 验收

- 网站目录 `uv run --locked pytest -q`：**43 passed**，一条既有 Starlette 弃用提示。新增测试在旧代码上先失败，覆盖 102#4 → Q-A → source-02、来源的关联 Q-B、关联删除、伪造问题及撤下楼层。
- 根目录 `. .\enter-community-env.ps1`，运行 `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`。除原有同账号、双端发表、Q-A 待核验检查外，实际读取网站 HTML，核对 102#4 → Q-A → source-02 → 102#4 的链接。
- 独立 Chromium 和临时网站实际点击第 4 楼的问题链接、E2 特例来源和返回第 4 楼；Q-A 的总体状态与事件撤回仍可见。仅已有 `/favicon.ico` 404；独立浏览器与临时网站已关闭。本次浏览器点击先于最后补充的“来源关联问题”文字，后者由网站测试覆盖。
- 正在提供给用户的 `127.0.0.1:8000` 演示服务未重启，核对 Q-A 的来源链接和 source-01 的问题链接仍可见。该运行中的旧进程尚未装载本轮 Python 逻辑，用户可在方便时重新启动查看完整新导航。
- 本轮未修改小程序或 Flutter 代码；其最近全量测试与 Android 构建回执分别见 L46、L45，未重复运行。微信开发者工具完整 GUI 编译、微信与 Android 真机、Mac/iOS 仍待验。

## 同步

以上项目文件与记录逐项同步至独立 `community-local-baseline`，提交号见 L47 车道。仅本机提交，未推送或修改服务器检出、正式研究库；原工程和快照不自动同步。
