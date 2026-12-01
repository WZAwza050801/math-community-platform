"""Recover pinned public arXiv source into a separate, version-recorded private cache."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import secrets
import tarfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

IDENTIFIER = r'(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})'
MAX_DOWNLOAD = 10_000_000
MAX_EXPANDED = 40_000_000
MAX_TEX = 20_000_000
MAX_MEMBERS = 1000
FORMAT = 'l188-arxiv-source-v1'


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_metadata(raw: bytes, expected: set[str]) -> dict:
    if len(raw) > 2_000_000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Unsafe or excessive metadata')
    root = ET.fromstring(raw)
    ns = {'a': 'http://www.w3.org/2005/Atom'}
    result = {}
    for entry in root.findall('a:entry', ns):
        identity = entry.findtext('a:id', namespaces=ns) or ''
        match = re.fullmatch(r'https?://arxiv\.org/abs/(' + IDENTIFIER + r')v([1-9]\d*)', identity, re.I)
        updated = entry.findtext('a:updated', namespaces=ns) or ''
        if not match or match.group(1) not in expected or match.group(1) in result or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', updated):
            raise ValueError('Unexpected or duplicate arXiv metadata')
        result[match.group(1)] = {'version': int(match.group(2)), 'updated': updated}
    if set(result) != expected:
        raise ValueError('Metadata does not cover requested papers')
    return result


def select_tex(raw: bytes) -> tuple[str, bytes]:
    if not raw or len(raw) > MAX_DOWNLOAD:
        raise ValueError('Download empty or too large')
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            payload = stream.read(MAX_EXPANDED + 1)
    else:
        payload = raw
    if len(payload) > MAX_EXPANDED:
        raise ValueError('Expanded source too large')
    candidates = []
    try:
        tar = tarfile.open(fileobj=io.BytesIO(payload), mode='r:')
    except tarfile.ReadError:
        tar = None
    if tar:
        with tar:
            members = tar.getmembers()
            if len(members) > MAX_MEMBERS or sum(max(m.size, 0) for m in members) > MAX_EXPANDED:
                raise ValueError('Archive too large')
            for item in members:
                path = PurePosixPath(item.name)
                if (path.is_absolute() or '..' in path.parts or '\\' in item.name or ':' in item.name
                        or (not item.isfile() and not item.isdir())):
                    raise ValueError('Unsafe archive member')
                if not item.isfile() or not item.name.lower().endswith(('.tex', '.ltx')):
                    continue
                if item.size > MAX_TEX:
                    raise ValueError('TeX member too large')
                stream = tar.extractfile(item)
                if stream is None:
                    raise ValueError('Unreadable TeX member')
                content = stream.read(MAX_TEX + 1)
                if len(content) != item.size:
                    raise ValueError('Incomplete TeX member')
                if b'\\documentclass' in content and b'\\begin{document}' in content:
                    candidates.append((item.name, content))
    else:
        if len(payload) <= MAX_TEX and b'\\documentclass' in payload and b'\\begin{document}' in payload:
            candidates.append(('source.tex', payload))
    if len(candidates) != 1:
        raise ValueError('No unique main TeX source')
    candidates[0][1].decode('utf-8', errors='strict')
    return candidates[0]


def _write_new(path: Path, content: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(content)


def _cached_evidence(tex: Path, identity: str) -> dict | None:
    manifest = tex.with_suffix('.source.json')
    if manifest.is_symlink():
        raise ValueError('Recovered source manifest is a symlink')
    if not manifest.exists():
        return None
    archive = tex.with_suffix('.archive')
    metadata_file, ids_file = tex.parent/'metadata.xml', tex.parent/'ids.json'
    files = (tex, manifest, archive, metadata_file, ids_file)
    if (any(path.is_symlink() or not path.is_file() for path in files) or tex.stat().st_size > MAX_TEX
            or manifest.stat().st_size > 20000 or archive.stat().st_size > MAX_DOWNLOAD
            or metadata_file.stat().st_size > 2_000_000 or ids_file.stat().st_size > 20000):
        raise ValueError('Recovered source evidence is unavailable or too large')
    info = json.loads(manifest.read_text(encoding='utf-8'))
    identities = json.loads(ids_file.read_text(encoding='utf-8'))
    if (not isinstance(info, dict) or not isinstance(identities, list)
            or any(not isinstance(x, str) or not re.fullmatch(IDENTIFIER, x, re.I) for x in identities)
            or len(identities) != len(set(identities)) or identity not in identities):
        raise ValueError('Recovered source identity changed')
    raw_metadata = metadata_file.read_bytes()
    record = parse_metadata(raw_metadata, set(identities))[identity]
    expected_url = f'https://arxiv.org/src/{identity}v{record["version"]}'
    raw_archive, raw_tex = archive.read_bytes(), tex.read_bytes()
    member, extracted = select_tex(raw_archive)
    if (info.get('format') != FORMAT or info.get('status') != 'ready' or info.get('arxiv_id') != identity
            or type(info.get('version')) is not int or info.get('version') != record['version'] or info.get('source_updated') != record['updated']
            or info.get('source_url') != expected_url or info.get('metadata_sha256') != _sha(raw_metadata)
            or info.get('archive_sha256') != _sha(raw_archive) or info.get('tex_sha256') != _sha(raw_tex)
            or info.get('member') != member or raw_tex != extracted):
        raise ValueError('Recovered source evidence changed')
    try:
        if datetime.fromisoformat(info['fetched_at']).tzinfo is None:
            raise ValueError('Missing timezone')
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Recovered source time is invalid') from exc
    return info


def cached_evidence(tex: Path, identity: str) -> dict | None:
    """Verify the pinned metadata, archive and selected main source before reuse."""
    try:
        return _cached_evidence(tex, identity)
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, tarfile.TarError, EOFError) as exc:
        raise ValueError('Recovered source evidence is invalid') from exc


def recover(metadata_file: Path, ids_file: Path, output: Path, delay: float = 4.0) -> dict:
    identities = json.loads(ids_file.read_text(encoding='utf-8'))
    if (not isinstance(identities, list) or not 1 <= len(identities) <= 50
            or any(not isinstance(x, str) or not re.fullmatch(IDENTIFIER, x, re.I) for x in identities)
            or len(set(identities)) != len(identities) or delay < 3):
        raise ValueError('Invalid identities or request interval')
    raw_metadata = metadata_file.read_bytes()
    metadata = parse_metadata(raw_metadata, set(identities))
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    if output.is_symlink() or not output.is_dir():
        raise ValueError('Invalid cache directory')
    token = secrets.token_hex(16); lock = output / '.l188-recovery.lock'
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    results = []
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        for target, contents in ((output/'metadata.xml', raw_metadata), (output/'ids.json', ids_file.read_bytes())):
            if target.is_symlink():
                raise ValueError('Cache evidence must not be a symlink')
            if target.exists():
                if target.read_bytes() != contents:
                    raise ValueError('Existing cache metadata differs')
            else:
                _write_new(target, contents)
        last_request = 0.0
        for identity in identities:
            key = identity.replace('/', '_'); version = metadata[identity]['version']
            archive, tex, manifest = (output / (key + suffix) for suffix in ('.archive', '.tex', '.source.json'))
            if any(path.exists() for path in (archive, tex, manifest)):
                results.append({'arxiv': identity, 'status': 'existing_requires_verification'})
                continue
            if last_request:
                time.sleep(max(0, delay - (time.monotonic() - last_request)))
            url = f'https://arxiv.org/src/{identity}v{version}'
            request = urllib.request.Request(url, headers={'User-Agent': 'math-research-platform-source-check/1.0'})
            last_request = time.monotonic()
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    if response.status != 200 or response.geturl() != url:
                        raise ValueError('Unexpected source response or redirect')
                    raw = response.read(MAX_DOWNLOAD + 1)
                if not raw or len(raw) > MAX_DOWNLOAD:
                    raise ValueError('Download empty or too large')
                try:
                    member, data = select_tex(raw)
                    state, reason = 'ready', ''
                except (ValueError, UnicodeError, OSError, EOFError, tarfile.TarError) as exc:
                    member, data, state, reason = '', b'', 'needs_review', type(exc).__name__
                info = {'format': FORMAT, 'arxiv_id': identity, 'version': version, 'source_url': url,
                        'source_updated': metadata[identity]['updated'], 'metadata_sha256': _sha(raw_metadata),
                        'archive_sha256': _sha(raw), 'fetched_at': datetime.now(timezone.utc).isoformat(),
                        'status': state, 'member': member, 'tex_sha256': _sha(data) if data else '', 'reason': reason}
                _write_new(archive, raw)
                if data:
                    _write_new(tex, data)
                _write_new(manifest, json.dumps(info, ensure_ascii=True, indent=2).encode('utf-8'))
                results.append({'arxiv': identity, 'version': version, 'status': state})
            except urllib.error.HTTPError as exc:
                results.append({'arxiv': identity, 'version': version, 'status': 'fetch_failed', 'reason': 'HTTP-' + str(exc.code)})
                if exc.code == 429:
                    break
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                results.append({'arxiv': identity, 'version': version, 'status': 'fetch_failed', 'reason': type(exc).__name__})
        return {'results': results, 'metadata_sha256': _sha(raw_metadata),
                'unattempted': identities[len(results):]}
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metadata', type=Path, required=True)
    parser.add_argument('--ids', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(recover(args.metadata, args.ids, args.output), ensure_ascii=False))


if __name__ == '__main__':
    main()
