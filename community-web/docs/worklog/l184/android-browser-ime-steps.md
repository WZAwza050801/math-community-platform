# Android 模拟器中文输入记录

2026-11-29，独立临时 AVD：Android 15 / Google APIs x86_64，Chrome 124.0.6367.219；屏幕 1080×1920，密度 420 dpi。测试站点是仅本机隔离数据库的 `http://10.0.2.2:18955`，非正式站点。Gboard 在此 AVD 中添加「中文（简体）→拼音」，未登录 Google 账号。操作由 ADB 在模拟器触摸屏坐标注入，浏览器经独立的 ADB/CDP 连接，不读取宿主机浏览器资料。

1. 打开普通回复，在文本框获得焦点后，用 Gboard 地球键切换到拼音。
2. 在模拟器键盘实际点击 `zhongwen`，选择候选词「中文」；见 `android-browser-ime-candidate.png`。
3. 开启 Gboard 的 Inline composing 设置，再实际点击 `shuxue` 并选择「数学」；见 `android-browser-ime-inline-final.png`。页面接收到 `input` 事件，`data` 为「数学」，`isComposing=false`；**未观察到浏览器 `compositionstart`/`compositionupdate`/`compositionend`，故本次不能宣称覆盖该分支**。
4. `android-browser-ime-finish.js` 在同一回复中插入表情、等待草稿保存、刷新恢复、预览及发表，结果见 `android-browser-ime-finish.txt` 和 `android-browser-ime-published.png`。

拼音候选由 Gboard 在模拟器内产生；该记录不代表实体手机、其他输入法、长时间输入或离线网络条件下的完整表现。前一次测试脚本因多标签待确认草稿提示与预期文字不同而等待超时；已按页面实际状态修正脚本后通过，没有丢失输入。
