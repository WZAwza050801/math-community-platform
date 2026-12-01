# 关注、收藏与动态接口（L184）

这些接口在当前工作区实现并以隔离数据验证，尚未部署。原有 `/api/v1/me/feed` 和旧讨论详情接口保留原行为。公开讨论和专题的读取权限以服务端当前状态为准。

## 认证与缓存

所有接口都作用于当前登录账号。Bearer 请求沿用现有会话令牌；使用 Cookie 修改数据时，在 `X-CSRF-Token` 提交当前会话的 CSRF 值。网页表单提交对应的隐藏 CSRF 字段。私有列表和回执使用 `Cache-Control: private, no-store`。未登录返回 401；Cookie 写请求缺少或使用旧 CSRF 返回 403。

## 关注

| 方法和路径 | 行为 |
| --- | --- |
| `PUT /api/v1/me/follows/communities/{slug}` | 关注公开专题。 |
| `DELETE /api/v1/me/follows/communities/{slug}` | 取消关注专题。 |
| `PUT /api/v1/me/follows/users/{handle}` | 关注公开用户。 |
| `DELETE /api/v1/me/follows/users/{handle}` | 取消关注用户。 |

响应为 `{"following": true}` 或 `{"following": false}`。重复操作幂等。不能关注本人、已关闭的用户或相互屏蔽的用户；专题必须当前公开。目标不可见后仍可取消关注，取消不存在的关系返回 `false`。网页入口位于专题页及他人公开主页。

## 收藏与分组

| 方法和路径 | 行为 |
| --- | --- |
| `GET /api/v1/me/bookmark-groups` | 返回当前账号分组 `items`。 |
| `POST /api/v1/me/bookmark-groups` | JSON `{"name": "数论"}` 创建分组，返回 `id` 和 `name`。 |
| `PATCH /api/v1/me/bookmark-groups/{id}` | JSON `{"name": "新名称"}` 改名。 |
| `DELETE /api/v1/me/bookmark-groups/{id}` | 删除自建分组，并在同一事务内将其收藏移回默认组。 |
| `PUT /api/v1/me/bookmarks/{topic_id}` | JSON 可选 `groupId`；首次省略时放默认组，已收藏时省略则保留原组。 |
| `DELETE /api/v1/me/bookmarks/{topic_id}` | 取消收藏，即使讨论已不可见也允许本人移除。 |
| `GET /api/v1/me/bookmarks` | 本人的公开收藏列表。 |

默认组固定 ID 为 `default`，按账号惰性创建，不可改名或删除。名称展示保留原文，唯一性按 Unicode NFKC 和大小写折叠判定；分组名称最多 32 字符，每账号最多 20 个自建分组。分组已删除或属于其他账号时，移动操作返回 409。收藏动作仅接受当前公开的讨论；列表不会返回已隐藏讨论的标题、链接或总数。

收藏列表参数：`group` 为本人分组 ID，`q` 为最长 100 字符的标题关键词，`sort=saved|new|activity`，另有 `limit`（1–50，默认 20）和 `cursor`。响应包含 `items`、`nextCursor`。网页管理入口为 `/account/bookmarks`，无 JavaScript 时使用普通 GET 分页与 POST 表单。

收藏、关注动态和通知网页启用脚本时，初次加载、返回页面、重新聚焦和收到跨标签通知后，先隐藏原页面，再用现有通知摘要接口核对当前账号；失效、换号或无法核对时不显示旧内容和页头身份。无法核对可重试，输入框内容及当前筛选保留；换号后需重新打开对应页面，10 秒未完成的核对可重试。无 JavaScript 或脚本未加载时没有跨标签自动隐藏，刷新或重新打开才能重新向服务端验证；浏览器中已取得的页面内容无法由此从内存中撤回。旧页面的写表单仍由服务端按当前账号和 CSRF 校验，接口仍绑定当前账号，不依赖前端隐藏实现授权。

## 关注动态

`GET /api/v1/me/following-feed` 的 `scope` 为 `community`（默认）、`author` 或 `saved`；可选 `community` 限定公开专题，`sort=activity` 为默认，`scope=saved` 时还可选择 `sort=saved`。另有 `limit` 和 `cursor`。返回 `items`、`nextCursor` 和 `scope`；收藏动态仅向本人显示收藏时间和组名。

默认按最近公开活动时间倒序、主题 ID 升序；收藏时间排序按收藏时间倒序、主题 ID 升序。翻页绑定账号和查询条件，并重新检查关系、本人屏蔽列表与当前公开状态。目标撤下、取消关注或被屏蔽后，不再出现在后续响应中；过期或跨条件游标返回 409。网页入口 `/account/following` 支持原生下一页及可选的加载更多。

## 数据升级和范围

`site_app/social_schema.py` 提供增量表；`init_db` 可重复运行，收藏组采用 `(user_id, group_id)` 复合外键以防跨账号关联。升级和并发检查目前只针对隔离库；上线前仍需按项目治理流程备份并核验目标环境。数据结构和行为依据项目迭代书及 CC98 公开界面设计，未复制其代码或素材。逐卡测试、浏览器记录及未完成事项见 `../ITERATION_L184.md`。
