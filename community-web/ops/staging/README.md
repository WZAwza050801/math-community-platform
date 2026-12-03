# 学院测试服运行手册

项目部署在 node01 的 ~/Wholeworks/wanganan/math-research-platform。原 source 保留为历史检出。deploy/releases 按完整提交保存可重建发布，deploy/current 指向正在运行的发布。data/staging 只存测试服，runs 留运行和验收记录，backups/staging 只存该服务的经验证快照。

## 服务

- 入口由本项目的用户 systemd 服务监听 127.0.0.1:18640。学校接入方确定 HTTPS 入口后，由批准的代理转发到该端口。代理须限制请求体、连接并发和注册 / 登录频率，保留同源访问，使用可信证书。
- deploy/staging.env 由部署方维护，权限 0600。包含 SITE_ENV=staging、DEMO_FIXTURES=0、绝对路径 COMMUNITY_DB、独立的 SESSION_SECRET 和 PUBLIC_ORIGIN。接入代理时 PUBLIC_ORIGIN 改为实际 HTTPS 地址，再重启服务。
- /health/live 检查进程，/health/ready 另检查 SQLite 是否可读。发布后还要直接核对首页、新闻、讨论、问题档案、本人记录及站务操作。
- journalctl --user -u math-research-platform-staging 查询状态和请求耗时。日志只记录 HTTP 方法、路由模板、状态与耗时。用户资料、内容、通知和审核操作存数据库，权限按角色分开。运维日志不记录密码、验证码、会话令牌或请求正文。
- service 有自动故障重启、CPU 和内存上限。当前共享账号未启用 linger。若最后一个账号会话退出或服务器重启，需管理员提供持续运行的用户服务或系统服务。接入试用前用跨登出和重启验证确认。

## 校园邮箱注册

测试服只有在 PUBLIC_ORIGIN 为 HTTPS，且配置了本人授权的 SMTPS 发件人及校园邮箱域后才开放注册。将 PILOT_SMTP_HOST、PILOT_SMTP_PORT、PILOT_SMTP_FROM、PILOT_SMTP_AUTHORIZATION 和 PILOT_EMAIL_DOMAINS 写入权限为 0600 的 staging.env。QQ 邮箱可选 smtp.qq.com 的 465 端口，授权码由发件人自行生成和保管。备用邮箱验证发送只能用团队授权的发件账号。

使用 QQ 发件人时可在 Termius 运行以下命令。最后一项是隐藏输入，配置脚本只保存配置，服务接入批准的校园 HTTPS 入口后再重启。

```sh
cd ~/Wholeworks/wanganan/math-research-platform/deploy/current/community-web
.venv/bin/python -m ops.staging.configure_qq_mail
```

验证码保存为带密钥的摘要，30 分钟内只可使用一次。同一邮箱重发间隔至少 60 秒。校园登录有账号和服务总量限频。新账号密码使用带随机盐的 scrypt。注册、邮箱验证和成功登录按用户 ID 与时间留痕。密码找回、收件成功率及学校入口的限流仍需上线验收。

## 发布与恢复

1. 在 deploy/releases 建立新提交的目录，校验传输摘要，按 uv.lock 恢复 Python 3.12 依赖。在临时数据库跑离线测试。
2. 从正在运行的数据库制作快照，再记录当前发布指针。原子切换 deploy/current 后重启，检查 /health/ready 和关键页面。
3. 回退须遵守[回退边界](../../docs/rollback-boundaries.md)及[现有合成演练与限制](../recovery.md#合成附件撤下对账与旧版回退)：禁止把旧代码直接指向升级后的数据库，“能读取”不代表权限安全；恢复旧快照可能重新公开快照后已撤下或撤权的内容，并丢失后续写入。现有合成演练的 `rollback_ready=false`，不构成实际回退许可。切换前须停止新旧服务全部写入、确认无在途事务，使用 SQLite 在线备份等一致性方法保全并校验当前完整数据库和版本匹配的恢复快照，禁止只复制运行中可能含 WAL 的单个库文件；先在隔离副本中验证版本兼容、正文/引用/附件/通知权限及缓存，对账恢复点之后的撤下、撤权、改分和新增写入，明确保全与冲突处理方案，不能自动覆盖或合并。对外恢复还须验证隔离只读机制能阻止全部写入口；该机制目前未提供或验证，未完成对账及验证的恢复副本不得对外提供内容，也不能据合成演练宣称已有无损生产回退方案。
4. 每小时运行 math-research-platform-backup.timer。手工备份可运行 systemctl --user start math-research-platform-backup.service。备份使用 SQLite 在线备份、完整性检查和外键检查，目标文件同名时会拒绝覆盖。
5. 恢复演练用 .venv/bin/python -m ops.staging.snapshot BACKUP NEW_DATABASE。用新数据库启动临时服务并核对内容与账号。当前同机备份用于操作事故恢复。开试前需要确定独立存储、密钥、保留期和实际恢复联系人。

## 开放试用前的验收

- 用授权的试用数据核对网页和小程序。新闻来源、题目编号、楼层、审核状态及撤下后的可见性在两端一致。
- 真实邮箱完成注册、收信、验证、登录和退出。验证后才赋予写权限，发信失败和重发可恢复。试用账号只对授权参与者发放。
- 用 .venv/bin/python -m ops.staging.mixed NEW_DIRECTORY --users 100 --seconds 90 --campus-auth 在 Linux 上做混合验收。每人登录、提交一条回复、重复提交并读回私有和公开记录，同时覆盖新闻首页、目录、题目和搜索。用 --login-ramp 45 复跑分批进入的情形。再从授权的外部入口验证 HTTPS 路径并观察共享主机负载。
- 暂定混合负载 p95 目标为读取 1 秒、写入 2 秒，测试中无 5xx、无错号或丢写。逐步邀请试用同学，在开放更多席位前看错误率、读写耗时、SQLite 锁错误、备份最近成功时间和磁盘余量。
