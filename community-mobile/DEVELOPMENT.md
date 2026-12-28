# Mathesis 移动端开发任务

第一次接手先选负责的端，点编号，复制整段提示词。**第一轮建议跑通一条阅读路线**，从新闻进入讨论 102 的第 3 楼，打开 Q-A 和来源，再返回原楼。它同时检验接口、公式、定位与页面栈，使用合成数据就能复现。

## 分工与入口

| 负责人 | 先做哪项 | 必需工具与第一份交付 |
| --- | --- | --- |
| 微信小程序开发者 | [M04 专题搜索](miniprogram/DEVELOPMENT.md#m04) → [M07 点击走查](miniprogram/DEVELOPMENT.md#m07) → [M08 数据接入](miniprogram/DEVELOPMENT.md#m08) | Git、Node.js 22、微信开发者工具。先交跨页返回录屏、错误恢复截图及测试结果 |
| 网站与接口负责人 | [C03 公共读取](contracts/DEVELOPMENT.md#c03) → [C04 移动会话](contracts/DEVELOPMENT.md#c04) | Python 3.12、uv、FastAPI、pytest。提交可重现的成功、失权、撤下样例 |
| 双端 App 开发者 | [F11 公式与附件](app/DEVELOPMENT.md#f11) 和 [F09 登录状态](app/DEVELOPMENT.md#f09) | Flutter、Dart、锁定依赖。给出两种屏宽的公式结果与会话回归测试 |
| Android 维护人 | [D01 环境和设备](app/ANDROID_TASKS.md#d01) | Android Studio、SDK、JDK、模拟器。交可复现的调试构建与真机待测清单 |
| iOS 维护人 | [I01 构建条件](app/IOS_TASKS.md#i01) → [I02 启动](app/IOS_TASKS.md#i02) | Mac、Xcode、Flutter。交 iPhone 模拟器启动结果。真机、签名、TestFlight 分别记录 |

[微信小程序完整交接](miniprogram/DEVELOPMENT.md) · [Flutter 共用功能](app/DEVELOPMENT.md) · [安卓系统任务](app/ANDROID_TASKS.md) · [苹果系统任务](app/IOS_TASKS.md) · [接口清单](contracts/DEVELOPMENT.md)

## 协作顺序

1. **先复现，再认领。** 阅读本端 README、原规划与现有测试。记录代码提交、要解决的一个问题和复现条件。已有实现先做差异核对。保持原版页面结构、中文文案和交互，补齐加载中、空数据、失败、重试、无权限五种情形。
2. **先接只读，再接身份和写入。** 小程序维护原生页面，苹果与安卓共用 Flutter，服务端统一处理账户、题目权限与回执。对照 C03–C07 约定接口，在等待服务或设备时用脱敏样例做测试。客户端不能自行给账号增加权限。
3. **双端各自验收。** 使用[移动端共用手册](../community-design/research/移动端共用技术与验收手册.md)的 T01–T13 记录场景。Node、Flutter、开发者工具、模拟器、实体机、体验版分开报告。C08 核实兼容范围，F14 固定候选提交后交 D10 和 I10 签名测试，收齐双端回执后再结束 F14。
4. **分别交付。** 每张任务卡提交独立的可审阅改动与验证记录。保留校园网限制。对真实用户发送通知、设置正式凭据、上传、部署和发布需负责人明确授权。账号、密钥、真实题库与数据库不随交接包分发。

## 校园功能建议扩展

44 项原有移动端待办按原编号保留。以下 14 项用 X 标记，便于讨论网站能力向手机端延伸的优先级。逐项核实本分支已有能力和接口，再安排开发。历史批次中的 1090 道题需按实际可见范围核对，题库总数和审校通过数分别统计。

| 目标 | 服务端 | 小程序 | Flutter 及系统适配 | 验收时观察 |
| --- | --- | --- | --- | --- |
| 校园题库与出处 | [CX1](contracts/DEVELOPMENT.md#cx1) | [MX1](miniprogram/DEVELOPMENT.md#mx1) | [FX1](app/DEVELOPMENT.md#fx1) | 同一账号按题号打开相同版本，能查定义、来源和审核状态 |
| 更正通知 | [C05](contracts/DEVELOPMENT.md#c05) | 复核现有更正入口 | [FX2](app/DEVELOPMENT.md#fx2) | 从通知查看原记录，保留本人未发草稿 |
| 分享和邀请 | [CX2](contracts/DEVELOPMENT.md#cx2) | [MX2](miniprogram/DEVELOPMENT.md#mx2) | [FX3](app/DEVELOPMENT.md#fx3) | 扫码后确认加入，撤销的邀请不可再用 |
| 好友、消息 | [CX3](contracts/DEVELOPMENT.md#cx3) | [MX3](miniprogram/DEVELOPMENT.md#mx3) | [FX3](app/DEVELOPMENT.md#fx3) | 双机收发，断网恢复不重不漏 |
| 空间和文档 | [CX4](contracts/DEVELOPMENT.md#cx4) | [MX4](miniprogram/DEVELOPMENT.md#mx4) | [FX4](app/DEVELOPMENT.md#fx4) | 群聊、任务、提及可定位，冲突可恢复 |
| 手写与实时白板 | [CX4](contracts/DEVELOPMENT.md#cx4) | [MX4 先做入口](miniprogram/DEVELOPMENT.md#mx4) | [FX5](app/DEVELOPMENT.md#fx5) · [IX1](app/IOS_TASKS.md#ix1) | 对方在落笔后、抬笔前看见笔迹，重连后位置一致 |

## 可复用的交付记录

```text
任务编号与目标
代码提交、改动目录、服务版本
测试环境及设备、网络、测试角色
复现步骤、预期结果、实际结果
运行命令、通过数、失败数、跳过数
截图或日志位置（已脱敏）
未测试范围、所缺条件与负责人
回退方式与下一项任务
```
