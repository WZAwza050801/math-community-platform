"""Validate bounded user attachments before they enter the staging store."""

from __future__ import annotations

import hashlib
import io
import struct
import warnings
import zipfile
import zlib
from pathlib import PurePosixPath
from urllib.parse import quote

from PIL import Image, ImageChops, ImageCms, ImageStat, PngImagePlugin, UnidentifiedImageError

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
        raw = _validate_image(raw, image_format)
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


_ORIENTATION = {
    2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


class _ImageOutput(io.BytesIO):
    def write(self, data):
        if self.tell() + len(data) > MAX_FILE_BYTES:
            raise ApiError(413, 'file_too_large', '处理后的图片超过 20 MB。')
        return super().write(data)


def _image_bounds(image):
    width, height = image.size
    frames = getattr(image, 'n_frames', 1)
    if (width < 1 or height < 1 or width > 8192 or height > 8192 or frames > 200 or
            width * height * frames > 100_000_000):
        raise ValueError('image dimensions or frame count exceed limits')


def _image_signature(raw, expected, transform=None, profile=None):
    # Compare one decoded frame at a time; never retain the entire animation.
    with Image.open(io.BytesIO(raw), formats=(expected,)) as image:
        _image_bounds(image)
        count = getattr(image, 'n_frames', 1)
        result = [count, image.info.get('loop'), image.info.get('default_image', False)]
        pixels = 0
        for index in range(count):
            image.seek(index)
            _image_bounds(image)
            pixels += image.width * image.height
            if pixels > 100_000_000:
                raise ValueError('decoded frames exceed pixel budget')
            image.load()
            frame = _to_srgb(image, profile) if profile is not None else image
            frame = frame.transpose(transform) if transform is not None else frame
            digest = hashlib.sha256()
            for y in range(0, frame.height, 64):
                strip = frame.crop((0, y, frame.width, min(y + 64, frame.height)))
                digest.update(strip.convert('RGBA').tobytes())
            # RGBA conversion clips 16-bit grayscale; also compare native samples.
            native = None
            if frame.mode == 'I' or frame.mode.startswith('I;16'):
                native_digest = hashlib.sha256()
                for y in range(0, frame.height, 64):
                    native_digest.update(frame.crop((0, y, frame.width, min(y + 64, frame.height))).tobytes())
                native = (frame.mode, native_digest.digest())
            result.append((frame.size, image.info.get('duration'), image.info.get('disposal'),
                           image.info.get('blend'), getattr(image, 'disposal_method', None), digest.digest(), native))
        return result


def _source_profile(raw, expected, image):
    profile = None
    if expected == 'PNG':
        declarations = {}
        seen_pixels = animated = False
        for kind, data, _ in _png_chunks(raw):
            if kind in {b'IDAT', b'fdAT'}:
                seen_pixels = True
            if kind == b'acTL':
                animated = True
            if kind in {b'iCCP', b'sRGB', b'gAMA', b'cHRM', b'cICP', b'mDCV', b'cLLI'}:
                if seen_pixels or kind in declarations:
                    raise ValueError('duplicate or misplaced PNG color declaration')
                declarations[kind] = data
        if any(k in declarations for k in (b'cICP', b'mDCV', b'cLLI')):
            raise ValueError('unsupported PNG HDR color declaration')
        if b'iCCP' in declarations:
            if animated or raw[24] != 8 or raw[25] not in (2, 6) or len(declarations) != 1:
                raise ValueError('unsupported or conflicting PNG color profile')
            payload = declarations[b'iCCP']
            name, separator, compressed = payload.partition(b'\x00')
            if not separator or not 1 <= len(name) <= 79 or compressed[:1] != b'\x00':
                raise ValueError('invalid PNG ICC declaration')
            decoder = zlib.decompressobj()
            profile = decoder.decompress(compressed[1:], 1024 * 1024 + 1)
            if (not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or len(profile) > 1024 * 1024):
                raise ValueError('invalid or oversized PNG ICC stream')
        else:
            srgb = declarations.get(b'sRGB')
            if srgb is not None and (len(srgb) != 1 or srgb[0] > 3):
                raise ValueError('invalid PNG sRGB declaration')
            standard = {b'gAMA': struct.pack('>I', 45455),
                        b'cHRM': struct.pack('>8I', 31270, 32900, 64000, 33000, 30000, 60000, 15000, 6000)}
            if any(k in declarations and (srgb is None or declarations[k] != value) for k, value in standard.items()):
                raise ValueError('unsupported or conflicting PNG gamma/chromaticity')
    elif expected == 'JPEG':
        parts = {}
        total = None
        for marker, data in image.applist:
            if marker != 'APP2' or not data.startswith(b'ICC_PROFILE'):
                continue
            if len(data) < 14 or data[:12] != b'ICC_PROFILE\x00':
                raise ValueError('invalid JPEG ICC declaration')
            index, count = data[12:14]
            if not 1 <= index <= count or (total is not None and count != total) or index in parts:
                raise ValueError('invalid JPEG ICC segment sequence')
            total = count
            parts[index] = data[14:]
        if total is not None:
            if len(parts) != total:
                raise ValueError('incomplete JPEG ICC profile')
            profile = b''.join(parts[i] for i in range(1, total + 1))
    elif expected == 'WEBP':
        end = struct.unpack('<I', _span(raw, 4, 4))[0] + 8
        profiles = []
        declared = animated = False
        for kind, data in _webp_chunks(raw, 12, end):
            if kind == b'VP8X':
                declared = bool(_span(data, 0, 1)[0] & 0x20)
            elif kind == b'ICCP':
                profiles.append(data)
            elif kind in {b'ANIM', b'ANMF'}:
                animated = True
        if len(profiles) > 1 or declared != bool(profiles) or (profiles and animated):
            raise ValueError('invalid or animated WebP ICC declaration')
        if profiles:
            profile = profiles[0]
    if profile is not None:
        if (getattr(image, 'n_frames', 1) != 1 or image.mode not in {'RGB', 'RGBA'} or
                getattr(image, 'bits', 8) != 8 or not 132 <= len(profile) <= 1024 * 1024 or
                struct.unpack('>I', profile[:4])[0] != len(profile) or profile[36:40] != b'acsp' or
                profile[16:20] != b'RGB ' or profile[20:24] not in {b'XYZ ', b'Lab '}):
            raise ValueError('unsupported ICC profile or pixel format')
        tags = struct.unpack('>I', profile[128:132])[0]
        if tags > 4096 or 132 + tags * 12 > len(profile):
            raise ValueError('invalid ICC tag table')
        for index in range(tags):
            _, offset, size = struct.unpack_from('>4sII', profile, 132 + index * 12)
            if offset < 132 + tags * 12 or size < 8 or offset + size > len(profile):
                raise ValueError('invalid ICC tag bounds')
        if image.info.get('icc_profile') != profile:
            raise ValueError('ICC declaration was not consistently decoded')
        ImageCms.ImageCmsProfile(io.BytesIO(profile))
    return profile


def _to_srgb(image, profile):
    source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
    intent = struct.unpack('>I', profile[64:68])[0]
    if intent > 3:
        raise ValueError('unsupported ICC rendering intent')
    converted = ImageCms.profileToProfile(image.convert('RGB'), source, ImageCms.createProfile('sRGB'),
                                         renderingIntent=intent, outputMode='RGB')
    if image.mode == 'RGBA' or 'transparency' in image.info:
        converted.putalpha(image.convert('RGBA').getchannel('A'))
    return converted


def _validate_image(raw: bytes, expected: str) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            gif_container = None
            with Image.open(io.BytesIO(raw), formats=(expected,)) as image:
                _image_bounds(image)
                if expected == 'PNG':
                    _validate_png_streams(raw)
                elif expected == 'GIF':
                    # Validate compressed data even when orientation requires encoding.
                    gif_container = _strip_gif(raw)
                image.verify()
            with Image.open(io.BytesIO(raw), formats=(expected,)) as image:
                _image_bounds(image)
                profile = _source_profile(raw, expected, image)
                image.load()
                orientation = image.getexif().get(274, 1)
                if not isinstance(orientation, int) or orientation not in range(1, 9):
                    raise ValueError('invalid EXIF orientation')
                transform = _ORIENTATION.get(orientation)
                if transform is not None and getattr(image, 'n_frames', 1) > 1:
                    raise ValueError('cannot preserve oriented animation without re-encoding frames')
                if expected == 'JPEG' or transform is not None or profile is not None:
                    if (expected == 'PNG' and raw[24] == 16 and
                            image.mode != 'I' and not image.mode.startswith('I;16')):
                        raise ValueError('cannot preserve 16-bit multichannel PNG during encoding')
                    clean = _to_srgb(image, profile) if profile is not None else image.copy()
                    clean = clean.transpose(transform) if transform is not None else clean
                    transparency = None if profile is not None else clean.info.get('transparency')
                    clean.info.clear()
                    options = {}
                    if expected == 'JPEG':
                        if getattr(image, 'n_frames', 1) != 1:
                            raise ValueError('cannot preserve multi-frame JPEG')
                        clean = clean.convert('RGB')
                        options = {'quality': 95, 'subsampling': 0}
                    elif expected == 'WEBP':
                        options = {'lossless': True, 'exact': True}
                    elif transparency is not None:
                        options = {'transparency': transparency}
                    if expected == 'PNG' and (profile is not None or 'srgb' in image.info):
                        declaration = PngImagePlugin.PngInfo()
                        declaration.add(b'sRGB', b'\x00')
                        options['pnginfo'] = declaration
                    output = _ImageOutput()
                    clean.save(output, format=expected, **options)
                    result = output.getvalue()
                    if expected == 'JPEG':
                        # Check the decoded output against the transformed RGB source.
                        # JPEG is lossy; reject if any channel's mean error exceeds 8/255.
                        with Image.open(io.BytesIO(result), formats=('JPEG',)) as decoded:
                            _image_bounds(decoded)
                            decoded.load()
                            if decoded.size != clean.size:
                                raise ValueError('JPEG dimensions changed')
                            for y in range(0, clean.height, 64):
                                box = (0, y, clean.width, min(y + 64, clean.height))
                                difference = ImageChops.difference(clean.crop(box), decoded.crop(box).convert('RGB'))
                                if max(ImageStat.Stat(difference).mean) > 8:
                                    raise ValueError('JPEG appearance changed during encoding')
                else:
                    result = (gif_container if expected == 'GIF' else
                              {'PNG': _strip_png, 'WEBP': _strip_webp}[expected](raw))
            if len(result) > MAX_FILE_BYTES:
                raise ApiError(413, 'file_too_large', '处理后的图片超过 20 MB。')
            if expected != 'JPEG' and _image_signature(raw, expected, transform, profile) != _image_signature(result, expected):
                raise ValueError('image appearance or animation changed')
            return result
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, TypeError, IndexError, OverflowError,
            SyntaxError, EOFError, struct.error, zlib.error, ImageCms.PyCMSError,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ApiError(422, 'invalid_image', '图片损坏、与扩展名不匹配或无法安全保留图片效果。') from None


def _span(raw, offset, length):
    if offset < 0 or length < 0 or offset + length > len(raw):
        raise ValueError('truncated image container')
    return raw[offset:offset + length]


def _png_chunks(raw):
    if _span(raw, 0, 8) != b'\x89PNG\r\n\x1a\n':
        raise ValueError('invalid PNG signature')
    offset = 8
    while offset < len(raw):
        length, kind = struct.unpack('>I4s', _span(raw, offset, 8))
        block = _span(raw, offset, length + 12)
        if zlib.crc32(block[4:-4]) != struct.unpack('>I', block[-4:])[0]:
            raise ValueError('PNG checksum mismatch')
        yield kind, block[8:-4], block
        offset += len(block)
        if kind == b'IEND':
            if length:
                raise ValueError('invalid PNG terminator')
            return
    raise ValueError('missing PNG terminator')


class _PngStream:
    def __init__(self, width, height, depth, color, interlace):
        channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
        passes = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
                  (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)) if interlace else ((0, 0, 1, 1),)
        self.budget = 0
        for x, y, dx, dy in passes:
            columns = max(0, (width - x + dx - 1) // dx)
            rows = max(0, (height - y + dy - 1) // dy)
            if columns and rows:
                self.budget += rows * (1 + (columns * channels * depth + 7) // 8)
        self.decoder = zlib.decompressobj()
        self.size = 0

    def feed(self, data):
        # Both input and expanded output are bounded; never collect scanlines.
        for offset in range(0, len(data), 65536):
            pending = data[offset:offset + 65536]
            while pending:
                if self.decoder.eof:
                    raise ValueError('PNG data after zlib EOF')
                decoded = self.decoder.decompress(pending, min(65536, self.budget - self.size + 1))
                self.size += len(decoded)
                if self.size > self.budget or self.decoder.unused_data:
                    raise ValueError('PNG stream exceeds scanline layout or zlib EOF')
                pending = self.decoder.unconsumed_tail

    def finish(self):
        if not self.decoder.eof or self.decoder.unused_data or self.decoder.unconsumed_tail or self.size != self.budget:
            raise ValueError('incomplete PNG scanlines or compressed stream')


def _validate_png_streams(raw):
    geometry = None
    active = None
    active_kind = None
    pending_frame = None
    idat = closed = False
    declared = None
    frames = sequence = pixels = 0
    for kind, data, _ in _png_chunks(raw):
        if geometry is None:
            if kind != b'IHDR' or len(data) != 13:
                raise ValueError('missing PNG header')
            width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', data)
            allowed = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
            if (color not in allowed or depth not in allowed[color] or compression or filtering or
                    interlace not in (0, 1) or not 1 <= width <= 8192 or not 1 <= height <= 8192):
                raise ValueError('unsupported PNG layout')
            geometry = (width, height)
            continue
        if not kind[0] & 32 and kind not in {b'IHDR', b'PLTE', b'IDAT', b'IEND'}:
            raise ValueError('unknown critical PNG chunk')
        if kind == b'IHDR':
            raise ValueError('duplicate PNG header')
        if idat and kind != b'IDAT':
            closed = True
        if kind == b'acTL':
            if declared is not None or idat or len(data) != 8:
                raise ValueError('invalid APNG declaration')
            declared, _ = struct.unpack('>II', data)
            if not 1 <= declared <= 200 or width * height * declared > 100_000_000:
                raise ValueError('APNG frame budget exceeded')
        elif kind == b'fcTL':
            if declared is None or len(data) != 26 or pending_frame is not None:
                raise ValueError('invalid APNG frame control')
            if active is not None:
                active.finish()
                active = None
            seq, fw, fh, x, y, _, _, disposal, blend = struct.unpack('>IIIIIHHBB', data)
            if (seq != sequence or not 1 <= fw <= width or not 1 <= fh <= height or
                    x + fw > width or y + fh > height or disposal > 2 or blend > 1):
                raise ValueError('invalid APNG frame geometry or sequence')
            if not idat and (fw, fh, x, y) != (width, height, 0, 0):
                raise ValueError('APNG default frame must match canvas')
            sequence += 1
            frames += 1
            if frames > declared:
                raise ValueError('APNG has more controls than declared frames')
            pending_frame = (fw, fh)
        elif kind in {b'IDAT', b'fdAT'}:
            if kind == b'IDAT':
                if closed:
                    raise ValueError('nonconsecutive PNG IDAT')
                idat = True
            else:
                if not idat or declared is None or len(data) < 4:
                    raise ValueError('invalid APNG frame data')
                seq = struct.unpack('>I', data[:4])[0]
                if seq != sequence:
                    raise ValueError('invalid APNG data sequence')
                sequence += 1
                data = data[4:]
            if active is None:
                if kind == b'fdAT' and pending_frame is None:
                    raise ValueError('APNG data without frame control')
                fw, fh = pending_frame or geometry
                pending_frame = None
                pixels += fw * fh
                if pixels > 100_000_000:
                    raise ValueError('PNG expanded pixel budget exceeded')
                active = _PngStream(fw, fh, depth, color, interlace)
                active_kind = kind
            if kind != active_kind:
                raise ValueError('APNG IDAT and fdAT streams cannot share frame control')
            active.feed(data)
        elif kind == b'IEND':
            if active is None or pending_frame is not None or not idat or (declared is not None and frames != declared):
                raise ValueError('missing PNG frame data')
            active.finish()


def _strip_png(raw):
    output = _ImageOutput()
    output.write(_span(raw, 0, 8))
    keep = {b'IHDR', b'PLTE', b'tRNS', b'IDAT', b'IEND', b'acTL', b'fcTL', b'fdAT', b'sRGB'}
    for kind, _, block in _png_chunks(raw):
        if kind in keep:
            output.write(block)
        elif not kind[0] & 32:
            raise ValueError('unknown critical PNG chunk')
    return output.getvalue()


def _gif_subblocks_end(raw, offset):
    while True:
        size = _span(raw, offset, 1)[0]
        offset += 1
        _span(raw, offset, size)
        offset += size
        if not size:
            return offset


def _gif_image_data(raw, offset, pixels):
    minimum = _span(raw, offset, 1)[0]
    if not 2 <= minimum <= 8:
        raise ValueError('invalid GIF LZW minimum code size')
    end = _gif_subblocks_end(raw, offset + 1)

    def payload():
        position = offset + 1
        while raw[position]:
            size = raw[position]
            for index in range(position + 1, position + 1 + size):
                yield index, raw[index]
            position += size + 1

    source = iter(payload())
    clear = 1 << minimum
    table = [1] * clear + [0] * (4096 - clear)
    next_code = clear + 2
    width = minimum + 1
    previous = None
    buffer = bits = count = codes = 0
    last = None
    initialized = False
    while True:
        while bits < width:
            item = next(source, None)
            if item is None:
                raise ValueError('GIF is missing LZW EOI')
            last, value = item
            buffer |= value << bits
            bits += 8
        code = buffer & ((1 << width) - 1)
        buffer >>= width
        bits -= width
        codes += 1
        if codes > 2 * pixels + 4096:
            raise ValueError('GIF LZW scan budget exceeded')
        if not initialized and code != clear:
            raise ValueError('GIF must start with LZW CLEAR')
        initialized = True
        if code == clear:
            next_code = clear + 2
            width = minimum + 1
            previous = None
            continue
        if code == clear + 1:
            if count != pixels or next(source, None) is not None:
                raise ValueError('GIF has extra data after EOI or wrong pixel count')
            # Discard high padding bits in the last consumed byte.
            mask = (1 << (8 - bits)) - 1
            return end, last, raw[last] & mask
        if code < clear or clear + 2 <= code < next_code:
            length = table[code]
        elif code == next_code and previous is not None and next_code < 4096:
            length = previous + 1
        else:
            raise ValueError('invalid GIF LZW dictionary reference')
        count += length
        if count > pixels:
            raise ValueError('GIF expansion exceeds frame geometry')
        if previous is not None and next_code < 4096:
            table[next_code] = previous + 1
            next_code += 1
            if next_code == 1 << width and width < 12:
                width += 1
        previous = length


def _strip_gif(raw):
    header = _span(raw, 0, 13)
    canvas = struct.unpack('<HH', header[6:10])
    pixels = frames = 0
    offset = 13 + (3 * (2 ** ((header[10] & 7) + 1)) if header[10] & 128 else 0)
    output = _ImageOutput()
    output.write(_span(raw, 0, offset))
    while offset < len(raw):
        start = offset
        marker = _span(raw, offset, 1)[0]
        offset += 1
        if marker == 0x3b:
            output.write(b';')
            return output.getvalue()
        if marker == 0x2c:
            descriptor = _span(raw, offset, 9)
            x, y, width, height = struct.unpack('<HHHH', descriptor[:8])
            pixels += width * height
            frames += 1
            if (not width or not height or x + width > canvas[0] or y + height > canvas[1] or
                    pixels > 100_000_000 or frames > 200):
                raise ValueError('GIF frame exceeds geometry or pixel budget')
            offset += 9 + (3 * (2 ** ((descriptor[8] & 7) + 1)) if descriptor[8] & 128 else 0)
            offset, last, value = _gif_image_data(raw, offset, width * height)
            block = bytearray(_span(raw, start, offset - start))
            block[last - start] = value
            output.write(block)
        elif marker == 0x21:
            label = _span(raw, offset, 1)[0]
            offset = _gif_subblocks_end(raw, offset + 1)
            block = _span(raw, start, offset - start)
            if label == 0xff and block[3:14] == b'ICCRGBG1012':
                raise ValueError('GIF color profiles are unsupported')
            if label == 0xf9:
                if len(block) != 8 or block[2] != 4:
                    raise ValueError('invalid GIF graphic control')
                output.write(block)
            elif label == 0xff and block[2:3] == b'\x0b' and block[3:14] in (b'NETSCAPE2.0', b'ANIMEXTS1.0'):
                if len(block) != 19 or block[14:16] != b'\x03\x01':
                    raise ValueError('invalid GIF loop control')
                output.write(block)
            elif label == 0x01:
                # Plain text extensions can render content; stripping them would change the image.
                raise ValueError('GIF plain text rendering is unsupported')
        else:
            raise ValueError('invalid GIF block')
    raise ValueError('missing GIF terminator')


def _webp_chunks(raw, offset, end):
    while offset < end:
        kind, size = struct.unpack('<4sI', _span(raw, offset, 8))
        following = offset + 8 + size + (size & 1)
        if following > end:
            raise ValueError('truncated WebP chunk')
        yield kind, _span(raw, offset + 8, size)
        offset = following
    if offset != end:
        raise ValueError('invalid WebP length')


def _webp_block(kind, data):
    return kind + struct.pack('<I', len(data)) + data + (b'\x00' if len(data) & 1 else b'')


def _same_pixels(first, second):
    if first.size != second.size:
        raise ValueError('image dimensions changed during encoding')
    for y in range(0, first.height, 64):
        box = (0, y, first.width, min(y + 64, first.height))
        if first.crop(box).convert('RGBA').tobytes() != second.crop(box).convert('RGBA').tobytes():
            raise ValueError('image pixels changed during encoding')


def _encode_webp(image):
    clean = image.convert('RGBA')
    clean.info.clear()
    output = _ImageOutput()
    clean.save(output, format='WEBP', lossless=True, exact=True)
    result = output.getvalue()
    with Image.open(io.BytesIO(result), formats=('WEBP',)) as decoded:
        decoded.load()
        _same_pixels(clean, decoded)
    return result


def _strip_webp(raw):
    end = struct.unpack('<I', _span(raw, 4, 4))[0] + 8
    if raw[:4] != b'RIFF' or raw[8:12] != b'WEBP' or end < 12 or end > len(raw):
        raise ValueError('invalid WebP container')
    if not any(kind == b'ANMF' for kind, _ in _webp_chunks(raw, 12, end)):
        with Image.open(io.BytesIO(raw), formats=('WEBP',)) as image:
            _image_bounds(image)
            image.load()
            return _encode_webp(image)
    output = _ImageOutput()
    output.write(b'RIFF\x00\x00\x00\x00WEBP')
    canvas = None
    animation = False
    frames = pixels = 0
    for kind, data in _webp_chunks(raw, 12, end):
        if kind == b'VP8X':
            if len(data) != 10 or canvas is not None or not data[0] & 2:
                raise ValueError('invalid WebP extended animation header')
            canvas = (int.from_bytes(data[4:7], 'little') + 1, int.from_bytes(data[7:10], 'little') + 1)
            if max(canvas) > 8192:
                raise ValueError('WebP canvas exceeds limits')
            data = bytes([data[0] & 0x12]) + b'\x00\x00\x00' + data[4:]
        elif kind == b'ANIM':
            if len(data) != 6 or animation or canvas is None:
                raise ValueError('invalid WebP animation header')
            animation = True
        elif kind == b'ANMF':
            control = _span(data, 0, 16)
            x, y = (2 * int.from_bytes(control[i:i + 3], 'little') for i in (0, 3))
            width, height = (int.from_bytes(control[i:i + 3], 'little') + 1 for i in (6, 9))
            frames += 1
            pixels += width * height
            if (not animation or x + width > canvas[0] or y + height > canvas[1] or
                    control[15] & ~3 or frames > 200 or pixels > 100_000_000 or
                    canvas[0] * canvas[1] * frames > 100_000_000):
                raise ValueError('invalid WebP frame control or budget')
            local = _ImageOutput()
            local.write(b'RIFF\x00\x00\x00\x00WEBP')
            header = b'\x10\x00\x00\x00' + (width - 1).to_bytes(3, 'little') + (height - 1).to_bytes(3, 'little')
            local.write(_webp_block(b'VP8X', header))
            image_chunks = []
            for nested, value in _webp_chunks(data, 16, len(data)):
                if nested == b'ICCP':
                    raise ValueError('WebP frame color profile is unsupported')
                if nested in {b'ALPH', b'VP8 ', b'VP8L'}:
                    image_chunks.append(nested)
                    local.write(_webp_block(nested, value))
            if image_chunks not in ([b'VP8 '], [b'ALPH', b'VP8 '], [b'VP8L']):
                raise ValueError('invalid WebP frame bitstream layout')
            local.seek(4)
            local.write(struct.pack('<I', len(local.getvalue()) - 8))
            with Image.open(io.BytesIO(local.getvalue()), formats=('WEBP',)) as frame:
                _image_bounds(frame)
                frame.load()
                if frame.size != (width, height):
                    raise ValueError('WebP local frame dimensions changed')
                encoded = _encode_webp(frame)
            data = control + b''.join(_webp_block(k, v) for k, v in
                _webp_chunks(encoded, 12, len(encoded)) if k in {b'ALPH', b'VP8 ', b'VP8L'})
        elif kind in {b'VP8 ', b'VP8L', b'ALPH'}:
            raise ValueError('unexpected top-level WebP animation bitstream')
        else:
            continue
        output.write(_webp_block(kind, data))
    output.seek(4)
    output.write(struct.pack('<I', len(output.getvalue()) - 8))
    return output.getvalue()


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
