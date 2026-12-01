"""Small, metadata-free preview of an already-authorized public image."""

from __future__ import annotations

import io
import warnings

from PIL import Image, UnidentifiedImageError

from site_app.errors import ApiError


def image_thumbnail(raw: bytes, media_type: str) -> bytes:
    formats = {'image/png': 'PNG', 'image/jpeg': 'JPEG', 'image/webp': 'WEBP', 'image/gif': 'GIF'}
    if media_type not in formats:
        raise ApiError(404, 'not_found', '图片预览不可用。')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=(formats[media_type],)) as image:
                width, height = image.size
                if width < 1 or height < 1 or width > 8192 or height > 8192 or width * height > 70_000_000:
                    raise ApiError(404, 'not_found', '图片预览不可用。')
                image.seek(0)
                image.thumbnail((320, 180))
                clean = image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB')
                clean.info.clear()
                output = io.BytesIO()
                clean.save(output, format='PNG')
                return output.getvalue()
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise ApiError(404, 'not_found', '图片预览不可用。') from None
