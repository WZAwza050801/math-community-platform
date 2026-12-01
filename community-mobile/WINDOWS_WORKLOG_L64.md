# L64 小程序公式节点与源码回退

日期：2026-11-26。Windows、Node 22.23.2、Python 3.12 / uv、微信开发者工具自带 WXML/WXSS 编译器；隔离 SQLite 与合成内容。

## 修改

- `miniprogram/vendor/math/`：固定 KaTeX 0.16.47 和 `@rojer/katex-mini` 1.3.4，适配器的 KaTeX 引用改为工程内相对路径。20 个 WOFF2 字体嵌入本地 WXSS，不请求第三方字体 CDN；保留 KaTeX MIT 许可和适配器原始 npm 元数据、包完整性与来源记录。
- `miniprogram/utils/math_render.js`、`read_model.js`：把服务端同一正文中的 `\(…\)` 和 `$$…$$` 转成小程序 `rich-text` 节点，保留文本、金额和代码；无效表达式、资源加载失败、超长或超预算时保留源码。禁用可信命令并限制公式尺寸、宏展开和单页节点数据量；特殊字符还原为文本节点。
- `miniprogram/pages/discussion/detail.wxml`、`detail.js`、`app.wxss`：添加局部横向滚动及可回退的公式节点，提供“复制本楼正文”，复制时重查页面仍显示且楼层仍在当前数据中。
- `miniprogram/test/formula_render.test.js`、`discussion_problem_navigation.test.js`、`miniprogram/README.md`：覆盖公式节点、无效输入、缺少资源、数据预算、特殊字符、代码和复制范围，记录可复现入口和未验事项。

## 验收

- 加载项目环境后 `node --test`：**96 passed、1 skipped**。
- `community-mobile/scripts/wechat-local-check.ps1`：**16 个 WXML、25 个 JavaScript** 检查无错误；微信自带 `wcsc.exe -lc -o NUL app.wxss vendor/math/katex.wxss`：通过。仅检查模板、脚本语法和样式编译，不等于开发者工具整工程编译或运行。
- 小程序业务文件（不含测试及夹具）本机文件总计约 756277 字节；实际微信打包体积尚未测量。生成 WXSS 有 20 个内嵌字体、零远程字体 URL。
- `node community-mobile/scripts/joint_acceptance.mjs`：`ok: true`，同账号、讨论 102#3、问题 Q-A、来源和证据状态跨端一致。本轮没有修改网站或 Flutter，完整网站测试和 Flutter / Android 构建沿用 L62 / L63。

## 限制与交接

当前微信开发者工具窗口仍是 `pz-wx-catalog-de43`，本次未切换、未读取或修改其工程；数学社区的 IDE 整工程编译、`rich-text`、内嵌字体、SVG data URI、横向滚动、点击复制、iOS/Android 微信真机尚未验证。适配器 npm 元数据声明 ISC，但发布包没有独立 LICENSE 文件；正式分发前需核对完整授权和署名要求。资源缺失时源文回退，但若平台不支持部分字体或 SVG 而不报错，可能仍需在 GUI 中调整显示。真实 AppID、正式域名和微信登录另待配置。

用户 8000 演示服务未重启。项目文件逐项核对后同步独立 `community-local-baseline`，提交号见车道；未推送、发布或修改服务器与正式研究库。
