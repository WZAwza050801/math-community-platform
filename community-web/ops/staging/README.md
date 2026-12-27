# 校园内测运行手册

## 部署目录

示例服务以 `~/math-research-platform` 为根目录。`deploy/releases` 按版本保存程序，`deploy/current` 指向当前发布。`deploy/staging.env` 由部署方单独维护并限制读取。`data/staging`、`backups/staging` 和日志目录独立于 Git 工作树。服务与脚本是部署模板，请统一核对本机路径、服务用户和 SSH 别名后再使用。

## 应用启动

- 校园试读入口为 `site_app.internal_archive:app`。测试服设置 `SITE_ENV=staging`、`DEMO_FIXTURES=0`、`COMMUNITY_DB` 的绝对路径、独立的 `SESSION_SECRET` 和实际 HTTPS 来源 `PUBLIC_ORIGIN`。私钥、密钥与账户口令不得写入仓库。
- 校园模式设置 `PROBLEM_RESEARCH_ACCESS=campus` 和 `PROBLEM_RESEARCH_ROLE_GUARD=1`。完整目录还需要 `PROBLEM_TRIAL_FULL_CATALOG=1`、`PROBLEM_TRIAL_MANIFEST`、`PROBLEM_EDITORIAL_DB`、`PROBLEM_BODY_AUDIT_DB` 和 `PROBLEM_TRIAL_RELEASE_SELECTION`。各文件须属于同一批审核材料。
- 由部署方维护 HTTPS 入口，并在外层限定允许访问的网络。应用绑定回环地址。校验 Host、Origin、证书链与反向代理设置。通过 `/health/live` 检查存活，再检查一个受限页面与一个受限接口。
- 邮箱验证和欢迎邮件使用独立邮件服务配置。校园域名通过部署方的名单管理。部署前验证 TLS 和发件权限，测试阶段使用模拟发件服务。ORCID 授权需要应用所有者登记回调和密钥。

## 备份与恢复

`backup.sh` 从服务配置读取正在使用的 `COMMUNITY_DB`。配置不存在或数据文件不可读时应停止备份。定时任务在当前版本的 `community-web` 目录运行，部署时核对 systemd 工作目录。每次切换均记录切换前、后的快照和版本。恢复操作只能指向新建的隔离目录。

完整目录启用后，请使用 `ops.staging.campus_bundle` 维护 SQLite 快照与同名的配套材料。不要只复制数据库文件。以下占位变量须由运维人员在受控环境中设置。

```sh
python -B -m ops.staging.campus_bundle backup "$COMMUNITY_DB" "$SNAPSHOT"
python -B -m ops.staging.campus_bundle restore "$SNAPSHOT" "$NEW_DIRECTORY"
```

恢复后校验内容摘要、题号与版本选择，运行 SQLite 完整性和外键检查，核验角色未变化。对还原副本启动验证服务时，禁用真实邮件和外部授权配置。

## 邮件验收

验证码测试只在授权环境进行。使用隔离账号和模拟投递检查重发间隔、错误次数与过期。真实邮件认证信息由运维人员通过受限环境提供。错误日志不得记录口令、验证码或完整邮件。
