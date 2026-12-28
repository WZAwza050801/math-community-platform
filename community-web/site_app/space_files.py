"""Private files live in the room database, outside public discussion attachments."""
from io import BytesIO
from pathlib import PurePosixPath
from secrets import token_hex
from unicodedata import normalize
from urllib.parse import quote
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile
import zlib

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from site_app.campus_inbox import local_time, question_card
from site_app.campus_notes import preview
from site_app.campus_spaces import ROOT, member, missing, render, room_for
from site_app.errors import ApiError
from site_app.file_uploads import MAX_FILE_BYTES, validate_file
from site_app.space_board import HEADERS
from site_app.writes import (_body, _check_staff_csrf, _db, _now, _private_error,
                             _require_posting_allowed, _run)

SCHEMA = """
CREATE TABLE IF NOT EXISTS room_files (
    id TEXT PRIMARY KEY, room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
    actor TEXT NOT NULL REFERENCES users(forum_user_id), name TEXT NOT NULL, name_key TEXT NOT NULL,
    kind TEXT NOT NULL, media_type TEXT NOT NULL, created TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1, content BLOB NOT NULL, UNIQUE(room,name_key)
);
"""
FILES = ROOT+'/{rid}/files'
ITEM = FILES+'/{fid}'
ROOM_BYTES = 100 * 1024 * 1024
ROOM_COUNT = 100
PAGE = 12
TEXT_LIMIT = 16000
KINDS = {'pdf':'PDF', 'image':'图片', 'text':'文本与源码', 'docx':'Word', 'zip':'压缩包'}
FORMATS = {'pdf':'pdf', 'png':'image', 'jpg':'image', 'jpeg':'image', 'webp':'image', 'gif':'image',
           'txt':'text', 'md':'text', 'tex':'text', 'bib':'text', 'lean':'text', 'csv':'text',
           'json':'text', 'docx':'docx', 'zip':'zip'}
META = """SELECT f.id,f.name,f.kind,f.media_type,f.created,f.actor,f.revision,length(f.content) AS size,
    CASE WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS author,
    CASE WHEN u.closed THEN '' ELSE u.handle END AS handle"""
VISIBLE = """ FROM room_files f JOIN users u ON u.forum_user_id=f.actor WHERE f.room=?
    AND NOT EXISTS (SELECT 1 FROM blocks b WHERE (b.blocker_id=f.actor AND b.blocked_id=?)
                    OR (b.blocker_id=? AND b.blocked_id=f.actor))"""


def access(conn, request, rid, form=None):
    user = member(conn, request)
    room = room_for(conn, user['forum_user_id'], rid)
    if form is not None:
        _check_staff_csrf(user, form)
    return user, room


def lookup(conn, room, actor, fid, *, content=False):
    row = conn.execute(META + (',f.content' if content else '') + VISIBLE + ' AND f.id=?',
                       (room['id'], actor, actor, fid)).fetchone()
    if not row:
        missing()
    return row


def details(row, user, room):
    actor = user['forum_user_id']
    path = PurePosixPath(row['name'])
    size = row['size']
    label = f'{size} B' if size < 1024 else (f'{size/1024:.1f} KB' if size < 1048576 else f'{size/1048576:.1f} MB')
    return dict(row, when=local_time(row['created']), size_label=label, stem=path.stem, suffix=path.suffix,
                mine=row['actor']==actor, manage=actor in (row['actor'],room['owner']))


def filename(name):
    name = normalize('NFC', name)
    path = PurePosixPath(name)
    if (not path.stem.strip(' .') or name != name.strip() or len(name)>200
            or any(c in '/\\:*?"<>|' or ord(c)<32 or ord(c)==127 or '\u202a'<=c<='\u202e'
                   or '\u2066'<=c<='\u2069' for c in name)):
        raise ApiError(422, 'filename', '请使用不带路径和特殊控制符的文件名，最长 200 字。')
    if path.suffix[1:].lower() not in FORMATS:
        raise ApiError(415, 'type', '暂不支持此文件格式，请检查扩展名。')
    return name


def unique_name(conn, rid, name, exclude=''):
    key = name.casefold()
    if conn.execute('SELECT 1 FROM room_files WHERE room=? AND name_key=? AND id<>?', (rid,key,exclude)).fetchone():
        raise ApiError(409, 'duplicate', '空间中已有同名文件，请更换名称。')
    return key


def store(conn, request, rid, form, validated):
    user, room = access(conn, request, rid, form)
    _require_posting_allowed(conn, user)
    name, media, content = validated
    kind = FORMATS[PurePosixPath(name).suffix[1:].lower()]
    key = unique_name(conn, rid, name)
    count, used = conn.execute('SELECT count(*),coalesce(sum(length(content)),0) FROM room_files WHERE room=?',
                               (rid,)).fetchone()
    if count>=ROOM_COUNT or used+len(content)>ROOM_BYTES:
        raise ApiError(409, 'full', '空间文件已达容量上限，请先清理不需要的文件。')
    fid, now = token_hex(12), _now()
    conn.execute("""INSERT INTO room_files(id,room,actor,name,name_key,kind,media_type,created,content)
                    VALUES(?,?,?,?,?,?,?,?,?)""", (fid,rid,user['forum_user_id'],name,key,kind,media,now,content))
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (now,rid))
    return fid


def change(conn, request, rid, fid, form):
    user, room = access(conn, request, rid, form)
    actor = user['forum_user_id']
    row = lookup(conn, room, actor, fid)
    if actor not in (row['actor'],room['owner']):
        raise ApiError(403, 'forbidden', '只有上传者或空间创建人可管理此文件。')
    if str(form.get('revision')) != str(row['revision']):
        raise ApiError(409, 'changed', '文件已更新，请刷新后重新核对。')
    if form.get('action') == 'rename':
        _require_posting_allowed(conn, user)
        stem = form.get('stem')
        if not isinstance(stem, str) or not stem.strip(' .'):
            raise ApiError(422, 'filename', '请输入文件名。')
        name = filename(stem.strip()+PurePosixPath(row['name']).suffix)
        key = unique_name(conn, rid, name, fid)
        conn.execute('UPDATE room_files SET name=?,name_key=?,revision=revision+1 WHERE room=? AND id=?',
                     (name,key,rid,fid))
    elif form.get('action') == 'delete' and form.get('confirm') == 'yes':
        conn.execute('DELETE FROM room_files WHERE room=? AND id=?', (rid,fid))
    else:
        raise ApiError(422, 'invalid', '请确认文件操作。')
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (_now(),rid))


def reading(kind, suffix, raw):
    if kind == 'text':
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('gb18030')
    else:
        try:
            with ZipFile(BytesIO(raw)) as archive:
                if kind == 'zip':
                    names = archive.namelist()
                    return dict(entries=names[:100], truncated=len(names)>100)
                # Only read bounded document text. Do not resolve relationships or external media.
                info = archive.getinfo('word/document.xml')
                if info.file_size > 2*1024*1024:
                    return {}
                xml = archive.read(info).decode('utf-8-sig')
                if '<!DOCTYPE' in xml or '\x00' in xml:
                    return {}
                doc = ElementTree.fromstring(xml)
                ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                text = ''.join('\n' if node.tag == ns+'p' else node.text or ''
                               for node in doc.iter() if node.tag in (ns+'p', ns+'t')).strip()
        except (KeyError, BadZipFile, UnicodeError, ElementTree.ParseError, RuntimeError, ValueError, OSError, zlib.error):
            return {}
    if not text.strip():
        return {}
    part = text[:TEXT_LIMIT]
    result = dict(source=part, truncated=len(text)>TEXT_LIMIT)
    if suffix.lower()=='.md':
        result['html'] = preview(part)
    return result


def result(request, *, location=None, error=None):
    if request.headers.get('accept') == 'application/json':
        if error:
            return JSONResponse({'message':error.message}, status_code=error.status, headers=HEADERS)
        return JSONResponse({'location':location}, headers=HEADERS)
    if error:
        return _private_error(request, error)
    return RedirectResponse(location, status_code=303, headers=HEADERS)


def install(app):
    @app.get(FILES)
    def library(request: Request, rid: str, q: str = '', kind: str = '', mine: str = '', page: int = 1):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            actor = user['forum_user_id']
            if (kind and kind not in KINDS) or mine not in ('','1') or len(q)>120 or not 1<=page<=ROOM_COUNT:
                raise ApiError(422, 'invalid', '请检查搜索条件。')
            rows = conn.execute(META+VISIBLE+' ORDER BY f.created DESC,f.rowid DESC', (rid,actor,actor)).fetchall()
            needle = normalize('NFC', q.strip()).casefold()
            hits = [r for r in rows if (not kind or r['kind']==kind) and (not mine or r['actor']==actor)
                    and needle in (r['name']+' '+r['author']+' @'+r['handle']).casefold()]
            pages = max(1,(len(hits)+PAGE-1)//PAGE)
            page = min(page,pages)
            files = [details(r,user,room) for r in hits[(page-1)*PAGE:page*PAGE]]
        data = dict(room=room, csrf=user['csrf'], files=files, total=len(rows), found=len(hits), kinds=KINDS,
                    q=q, kind=kind, mine=mine, page=page, pages=pages, formats=FORMATS, item=None)
        return render(request, data, template='space_files.html')

    @app.get(ITEM)
    def file_preview(request: Request, rid: str, fid: str):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            row = lookup(conn,room,user['forum_user_id'],fid)
            item = details(row,user,room)
            raw = None
            if item['kind'] in ('text','zip','docx'):
                raw = conn.execute('SELECT content FROM room_files WHERE room=? AND id=?',(rid,fid)).fetchone()[0]
            question = question_card(conn, room['uid'])
        body = reading(item['kind'],item['suffix'],raw) if raw else {}
        return render(request, dict(room=room, csrf=user['csrf'], item=item, kinds=KINDS, question_info=question,
                                    body=body), template='space_files.html')

    @app.get(ITEM+'/check')
    def file_check(request: Request, rid: str, fid: str):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            row = lookup(conn,room,user['forum_user_id'],fid)
        return JSONResponse(dict(handle=user['handle'],revision=row['revision']),headers=HEADERS)

    @app.get(ITEM+'/download')
    @app.get(ITEM+'/image')
    def content(request: Request, rid: str, fid: str):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            row = lookup(conn,room,user['forum_user_id'],fid,content=True)
            inline = request.url.path.endswith('/image')
            if inline and row['kind']!='image':
                missing()
        mode = 'inline' if inline else 'attachment'
        headers = {**HEADERS, 'Content-Disposition':mode+"; filename*=UTF-8''"+quote(row['name'],safe=''),
                   'Content-Security-Policy':'sandbox', 'X-Content-Type-Options':'nosniff',
                   'Cross-Origin-Resource-Policy':'same-origin'}
        return Response(row['content'], media_type=row['media_type'] if inline else 'application/octet-stream',
                        headers=headers)

    @app.post(FILES)
    async def upload(request: Request, rid: str):
        try:
            with _db(request) as conn:
                user, _ = access(conn,request,rid)
                _require_posting_allowed(conn,user)
            length = request.headers.get('content-length','')
            if not length.isdecimal() or len(length)>9 or int(length)>MAX_FILE_BYTES+65536:
                raise ApiError(413, 'too_large', '单个文件不能超过 20 MB。')
            async with request.form(max_files=1,max_fields=3) as form:
                _check_staff_csrf(user,form)
                file = form.get('file')
                if not isinstance(file, UploadFile) or not file.filename:
                    raise ApiError(422, 'file', '请选择要上传的文件。')
                name = filename(file.filename)
                raw = await file.read(MAX_FILE_BYTES+1)
                validated = await run_in_threadpool(validate_file,name,raw)
                with _db(request) as conn:
                    fid = _run(conn,lambda:store(conn,request,rid,form,validated))
            return result(request,location=f'{ROOT}/{rid}/files/{fid}')
        except ApiError as exc:
            return result(request,error=exc)

    @app.post(ITEM)
    async def manage(request: Request, rid: str, fid: str):
        try:
            form = await _body(request)
            with _db(request) as conn:
                _run(conn,lambda:change(conn,request,rid,fid,form))
            dest = f'{ROOT}/{rid}/files'
            return result(request,location=dest if form['action']=='delete' else dest+'/'+fid)
        except ApiError as exc:
            return result(request,error=exc)
