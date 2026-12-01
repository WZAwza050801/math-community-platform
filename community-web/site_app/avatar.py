"""Owned, bounded PNG avatars and an additive SQLite schema."""
from __future__ import annotations

import io
import re
import struct
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from site_app.errors import ApiError
from site_app.image_uploads import MAX_UPLOAD_BYTES, normalize_png

MAX_AVATAR_BYTES = 1024 * 1024
AVATAR_DDL = """CREATE TABLE user_avatars (
  user_id TEXT NOT NULL PRIMARY KEY REFERENCES users(forum_user_id) ON DELETE CASCADE,
  content BLOB CHECK (content IS NULL OR (typeof(content) = 'blob' AND length(content) <= 1048576)),
  version INTEGER NOT NULL CHECK (version >= 1)
)"""


def ensure_schema(conn):
    from site_app.db import _attachment_ddl_signature

    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='user_avatars'").fetchone()
    if row is None:
        conn.execute(AVATAR_DDL)
        return
    if not row['sql'] or _attachment_ddl_signature(row['sql']) != _attachment_ddl_signature(AVATAR_DDL):
        raise RuntimeError('incompatible user_avatars table; migration stopped')


def parse_number(value, low: int, high: int, field: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,19}', value):
        raise ApiError(422, 'invalid_field', f'{field}无效。')
    number = int(value)
    if not low <= number <= high:
        raise ApiError(422, 'invalid_field', f'{field}无效。')
    return number


def prepare_avatar(raw: bytes, x: int, y: int, zoom: int) -> bytes:
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ApiError(413, 'image_too_large', '头像图片不能超过 2 MB。')
    normalize_png(raw)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=('PNG',)) as image:
                image.load()
                oriented = ImageOps.exif_transpose(image)
                mode = 'RGBA' if 'A' in oriented.getbands() or 'transparency' in oriented.info else 'RGB'
                clean = oriented.convert(mode)
                width, height = clean.size
                if min(width, height) < 160:
                    raise ApiError(422, 'invalid_image', '头像图片宽和高至少为 160 像素。')
                side = min(width, height) * 100 // zoom
                left = (width - side) * x // 1000
                top = (height - side) * y // 1000
                cropped = clean.crop((left, top, left + side, top + side)).resize((256, 256), Image.Resampling.LANCZOS)
                cropped.info.clear()
                output = io.BytesIO()
                cropped.save(output, format='PNG')
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, TypeError, SyntaxError, struct.error,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ApiError(422, 'invalid_image', '图片损坏或方向信息无效，请重新选择 PNG。') from None
    result = output.getvalue()
    if len(result) > MAX_AVATAR_BYTES:
        raise ApiError(413, 'image_too_large', '处理后的头像过大。')
    return result


def avatar_state(conn, user_id: str) -> tuple[int, bool]:
    row = conn.execute('SELECT version, content IS NOT NULL AS present FROM user_avatars WHERE user_id=?',
                       (user_id,)).fetchone()
    return (row['version'], bool(row['present'])) if row else (0, False)


def save_avatar(conn, user_id: str, expected: int, content: bytes | None) -> None:
    version, _ = avatar_state(conn, user_id)
    if version != expected or version >= 9223372036854775807:
        raise ApiError(409, 'conflict', '头像已在其他页面更新，请重新打开后再试。')
    conn.execute('INSERT INTO user_avatars(user_id, content, version) VALUES (?, ?, ?) '
                 'ON CONFLICT(user_id) DO UPDATE SET content=excluded.content, version=excluded.version',
                 (user_id, content, version + 1))
