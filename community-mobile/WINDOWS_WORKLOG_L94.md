# L94 Windows 网站演示启动入口

日期：2026-11-27。Windows、PowerShell 5.1 和 PowerShell 7、Python 3.12 / uv 与项目锁文件；合成账号和内容。

## 修改

- `community-web/start-demo.cmd` 和 `start-demo.ps1`：双击启动本机网站，设置 dev 环境、合成夹具及仅回环监听；演示数据库按端口保留在 `%LOCALAPPDATA%\MathCommunityDemo`。启动前检查端口，冲突时退出，不停止原有服务；可使用 `-Port` 指定端口。
- `community-web/README.md` 与小程序 README 说明启动、退出、数据位置和端口差异。小程序原工程的默认地址仍为 8000，替代端口不会自动作用于小程序。

## 实测

- 系统 Windows PowerShell 5.1 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File community-web\start-demo.ps1 -Port 28997`：成功启动，`/health/live` 为 live、网站首页 HTTP 200，首页接口返回两条新闻和十条热帖；合成账号 `lin.an@campus.example` 登录返回 `user-a`。Ctrl+C 后网站日志显示正常关闭。
- 当前 8000 已由原有进程占用；PowerShell 5.1 和 PowerShell 7 分别执行默认启动，均报端口占用并退出，原有服务的 `/health/live` 仍为 live。没有停止或重启该进程。
- 此次只改启动脚本和说明，没有更改网站或移动端业务代码。网站的完整测试基线见 L86；小程序最新结果见 L93。

## 限制与版本

演示数据是本地明文 SQLite，随运行保留，可被用户修改，不是正式服务或真实数据备份；目录的清理由用户自行决定。使用其他端口启动的网站不会自动与微信小程序或已有 Flutter 构建连接。开发者工具完整编译、微信真机和正式 AppID 仍待验。项目文件需逐项同步至独立本地 Git 快照，提交号见车道表；原工程与快照、服务器不自动同步，没有推送或部署。
