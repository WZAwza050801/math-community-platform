"""Bounded PNG decoding for the isolated local attachment workflow."""

from __future__ import annotations

import io
import warnings

from PIL import Image, UnidentifiedImageError

from site_app.errors import ApiError

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 8_000_000
MAX_DIMENSION = 4096


def normalize_png(raw: bytes) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=('PNG',)) as image:
                width, height = image.size
                if (width < 1 or height < 1 or width > MAX_DIMENSION or height > MAX_DIMENSION or
                        width * height > MAX_PIXELS or getattr(image, 'n_frames', 1) != 1):
                    raise ApiError(422, 'invalid_image', '图片尺寸过大或不是单张图片。')
                image.verify()
            with Image.open(io.BytesIO(raw), formats=('PNG',)) as image:
                image.load()
                mode = 'RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB'
                clean = image.convert(mode)
                clean.info.clear()
                output = io.BytesIO()
                clean.save(output, format='PNG')
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ApiError(422, 'invalid_image', '图片损坏或格式无效，请选择单张 PNG。') from None
    result = output.getvalue()
    if len(result) > MAX_UPLOAD_BYTES:
        raise ApiError(413, 'image_too_large', '处理后的图片超过 2 MB，请缩小后再试。')
    return result
