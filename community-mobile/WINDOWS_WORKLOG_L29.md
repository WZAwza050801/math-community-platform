# L29 Android 引用回复模拟器验收

日期：2026-11-26。环境：Windows、Android 35 x86_64 AVD `app01-poc`、Flutter 3.50.1 debug APK。网站为本机专用进程，`SITE_ENV=test`、`DEMO_FIXTURES=1`，数据库为系统临时目录中的独立 `math-l29-4249393eca5f4efa87f43097719be923.sqlite`，只含合成数据。

## 验收范围与步骤

1. 确认端口 8000 没有网站响应、没有连接的 Android 设备或已启动模拟器。以 `uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port 8000` 启动专用合成网站；APK 配置的 API origin 是 `http://10.0.2.2:8000`。
2. 无窗口启动 `emulator -avd app01-poc -no-window -no-audio -no-boot-anim`；安装 `community-mobile/app/build/app/outputs/flutter-apk/app-debug.apk`。APK SHA-256 为 `7F23EEB5A5FB22E2D4BBF8E05423E3196BAA332A38A6D3A073E3972ECEA18FB8`，与 L28 构建一致。
3. 在 AVD 的“我的”页使用内置合成账号 `lin.an@campus.example` 登录；回首页，从“学院简讯：数论讨论进入第三楼”进入讨论 102 第 3 楼，点击“对第 3 楼提出质疑”。编辑器显示第 3 楼真实正文的摘录。
4. 用 ADB 输入 `L29-first-question` 并提交，屏幕显示“回复已发布：第 12 楼。”；重新点同一楼层的质疑入口，输入 `L29-second-question` 并提交，显示第 13 楼。
5. 通过 `GET /api/v1/discussions/102?postNumber=3` 独立读回两条，正文与输入一致，两条的 `quoteRef` 都指向 `102#3`，且摘录来自原楼；`GET /api/v1/problems/Q-A` 返回 `pending_verification`。网站日志中两个回复 POST 均为 HTTP 200。
6. 通过 `adb -s emulator-5554 emu kill` 关闭本次启动的 AVD，停止本次专用网站进程。临时数据库留在系统临时目录供排查，不包含真实用户数据。

## 结果和限制

- Android AVD 上的实际登录、引用、用户输入、同楼两次独立发送及网站 API 读回通过。使用 `adb shell input text` 输入 ASCII 合成文字；中文输入法、实体设备和不同 Android 厂商未验。
- 本轮未模拟网络丢响应或跨进程恢复；未知结果防重复由 L28 的组件测试覆盖，系统恢复和账号切换仍需专项运行验收。
- 未改业务源码；本记录需要同步至独立 `community-local-baseline`，只本地提交。未修改服务器检出、正式研究库或远端仓库。
