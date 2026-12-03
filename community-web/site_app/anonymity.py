"""W8-04 匿名发言与匿名追踪：D02 策略先落文案，再由投影层统一执行。

规则（先定再开放）：
- 匿名只影响「读者看到的身份」。数据库始终保存真实作者（`posts.author_id`），站务页照常显示真实昵称并标「匿名」。
- 默认展示公开身份：匿名必须由作者在发表时显式勾选，未勾选即公开，不推断、不默认匿名。
- 匿名楼层的对外身份固定为同一枚标识（handle `anonymous` / 昵称「匿名用户」），不编号、不带楼层后缀，
  平台不提供按账号关联匿名楼层的入口；正文主动透露的信息仍可能识别身份，站务可按真实账号追溯。
- 四件套一致：搜索与列表本就不输出作者字段；通知正文不含发言人身份；引用与深链接一律显示同一枚匿名标识；
  关注流按专题聚合，不出现「匿名作者」这个可关注对象。
- 跨楼追踪关闭：按账号筛选排除匿名楼层；首楼匿名时 `author=op` 回退全部楼层，避免关联楼主的实名回复。
  匿名楼层也不提供「只看 TA」「按账号屏蔽」入口；违规内容仍可举报，由站务按真实账号处置。
- 匿名楼层不显示「楼主」标记，首楼匿名时整个主题都不显示楼主标记，避免与同作者的实名回复互相对照。
- 本人仍可更正自己的匿名楼层（服务端按真实账号判定归属），公开资料页的贡献列表不列匿名楼层，避免自我识别。
"""

ANONYMOUS_HANDLE = 'anonymous'
ANONYMOUS_NICKNAME = '匿名用户'
RESERVED_HANDLES = frozenset({ANONYMOUS_HANDLE})

_TRUE = {'1', 'on', 'true', 'yes'}


def is_anonymous(row) -> bool:
    """Read the stored flag from a sqlite row/dict; missing column means公开."""
    try:
        return bool(row['anonymous'])
    except (KeyError, IndexError):
        return False


def parse_flag(payload: dict) -> int:
    """Normalize the composer checkbox. Absent/empty means公开（默认展示公开身份）。"""
    raw = payload.get('anonymous')
    if raw is None:
        return 0
    if isinstance(raw, bool):
        return int(raw)
    if isinstance(raw, int):
        return 1 if raw == 1 else 0
    return 1 if str(raw).strip().lower() in _TRUE else 0


def author_view(handle: str, nickname: str, anonymous) -> dict:
    """Public projection of one floor's author. Single place so every surface agrees."""
    if anonymous:
        return {'handle': ANONYMOUS_HANDLE, 'nickname': ANONYMOUS_NICKNAME}
    return {'handle': handle, 'nickname': nickname}


def masked_nickname(nickname: str, anonymous) -> str:
    return ANONYMOUS_NICKNAME if anonymous else nickname


def author_filter_excludes_anonymous(author: str) -> bool:
    """Any explicit author filter must not surface anonymous floors (that would link them)."""
    return author not in {'all', ''}


def reserved_author_filter(value: str) -> bool:
    return (value or '').strip().lower() in RESERVED_HANDLES
