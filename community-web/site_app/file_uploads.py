"""Validate bounded user attachments before they enter the staging store."""

from __future__ import annotations

import io
import warnings
import zipfile
from pathlib import PurePosixPath
from urllib.parse import quote

from PIL import Image, ImageSequence, UnidentifiedImageError

from site_app.errors import ApiError

MAX_FILE_BYTES = 20 * 1024 * 1024
_IMAGES = {'.png': ('PNG', 'image/png'), '.jpg': ('JPEG', 'image/jpeg'),
           '.jpeg': ('JPEG', 'image/jpeg'), '.webp': ('WEBP', 'image/webp'), '.gif': ('GIF', 'image/gif')}
_TEXT = {'.txt', '.tex', '.md', '.csv', '.json', '.yaml', '.yml', '.toml', '.xml', '.html', '.css',
         '.py', '.js', '.jsx', '.ts', '.tsx', '.c', '.h', '.cpp', '.hpp', '.rs', '.java', '.go',
         '.sh', '.sql', '.r', '.m', '.jl', '.ipynb', '.lean', '.v', '.agda', '.thy', '.sage',
         '.wl', '.f90', '.bib'}
_DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def content_disposition(name: str, media_type: str) -> str:
    action = 'inline' if media_type.startswith('image/') or media_type == 'application/pdf' else 'attachment'
    return action + "; filename*=UTF-8''" + quote(name, safe='')


def validate_file(name: str, raw: bytes) -> tuple[str, str, bytes]:
    if (not isinstance(name, str) or not name.strip() or len(name) > 200 or name != name.strip() or
            any(ord(c) < 32 or ord(c) == 127 or c in '/\\' for c in name) or name in {'.', '..'}):
        raise ApiError(422, 'invalid_filename', '文件名无效。')
    if not raw:
        raise ApiError(422, 'empty_file', '文件为空。')
    if len(raw) > MAX_FILE_BYTES:
        raise ApiError(413, 'file_too_large', '单个文件不能超过 20 MB。')
    suffix = PurePosixPath(name).suffix.lower()
    if suffix in _IMAGES:
        image_format, media_type = _IMAGES[suffix]
        _validate_image(raw, image_format)
    elif suffix == '.pdf':
        if not raw.startswith(b'%PDF-') or b'%%EOF' not in raw[-2048:]:
            raise ApiError(422, 'invalid_file', 'PDF 文件内容无效。')
        media_type = 'application/pdf'
    elif suffix in {'.zip', '.docx'}:
        _validate_zip(raw, docx=suffix == '.docx')
        media_type = _DOCX if suffix == '.docx' else 'application/zip'
    elif suffix in _TEXT:
        if b'\x00' in raw:
            raise ApiError(422, 'invalid_file', '文本文件包含无效内容。')
        try:
            raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:
                raw.decode('gb18030')
            except UnicodeDecodeError:
                raise ApiError(422, 'invalid_file', '文本文件编码无法识别。') from None
        media_type = 'text/plain'
    else:
        raise ApiError(415, 'unsupported_media', '不支持该文件类型。')
    return name, media_type, raw


def _validate_image(raw: bytes, expected: str) -> None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=(expected,)) as image:
                width, height = image.size
                frames = getattr(image, 'n_frames', 1)
                if (width < 1 or height < 1 or width > 8192 or height > 8192 or frames > 200 or
                        width * height * frames > 100_000_000):
                    raise ApiError(422, 'invalid_image', '图片尺寸或帧数过大。')
                image.verify()
            with Image.open(io.BytesIO(raw), formats=(expected,)) as image:
                for frame in ImageSequence.Iterator(image):
                    frame.load()
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise ApiError(422, 'invalid_image', '图片损坏或与扩展名不匹配。') from None


def _validate_zip(raw: bytes, *, docx: bool) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if len(entries) > 10000 or sum(item.file_size for item in entries) > 200 * 1024 * 1024:
                raise ApiError(422, 'invalid_file', '压缩文件展开后过大。')
            names = set()
            for item in entries:
                name = item.filename
                if ('\\' in name or name.startswith('/') or '..' in PurePosixPath(name).parts or '\x00' in name):
                    raise ApiError(422, 'invalid_file', '压缩文件包含无效路径。')
                names.add(name)
            if docx and not {'[Content_Types].xml', '_rels/.rels', 'word/document.xml'} <= names:
                raise ApiError(422, 'invalid_file', 'DOCX 文件结构无效。')
    except ApiError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError, RuntimeError):
        raise ApiError(422, 'invalid_file', '压缩文件损坏。') from None
