"""Version-bound, member-only reading of the isolated Mathesis paper archive."""
from __future__ import annotations

import base64
import hashlib
import re
import sqlite3
from contextlib import closing
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import Response

from site_app.errors import ApiError
from site_app.file_uploads import content_disposition
from site_app.main import _conn, _page, templates
from site_app.problem_editorial_store import digest
from site_app.research_access_l184 import may_read_candidates
from site_app.trial_editions import content_digest


_MAX_DOCUMENT_BYTES = 64 * 1024 * 1024
_REF = re.compile(r'[A-Za-z0-9_-]{1,200}')
_SHA256 = re.compile(r'[0-9a-f]{64}')
_PAGE = re.compile(r'page=([1-9][0-9]{0,5})')
_TEX_LINES = re.compile(r'(?:论文源码|TeX)[^。；]*?第\s*(\d+)(?:\s*[–—-]\s*(\d+))?\s*行')


def document_ref(value: str) -> str:
    """Encode real identifiers such as math/0204325v4 without path separators."""
    return base64.urlsafe_b64encode(value.encode('utf-8')).decode('ascii').rstrip('=')


def _document_id(reference: str) -> str:
    if not _REF.fullmatch(reference):
        raise ApiError(404, 'not_found', '原文资料不存在或不可访问。')
    try:
        value = base64.b64decode(reference + '=' * (-len(reference) % 4), altchars=b'-_', validate=True).decode('utf-8')
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(404, 'not_found', '原文资料不存在或不可访问。') from exc
    if (not value or len(value) > 160 or '\\' in value or '\x00' in value
            or any(part in ('', '.', '..') for part in value.split('/'))):
        raise ApiError(404, 'not_found', '原文资料不存在或不可访问。')
    return value


def _unavailable() -> ApiError:
    return ApiError(404, 'not_found', '原文资料不存在或不可访问。')


def _private_headers() -> dict[str, str]:
    return {
        'Cache-Control': 'private, no-store',
        'X-Content-Type-Options': 'nosniff',
        'Referrer-Policy': 'no-referrer',
        'Content-Security-Policy': "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                                   "worker-src 'self' blob:; connect-src 'self'; img-src 'self' data: blob:; "
                                   "font-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
    }


class TrialResearchArchive:
    def __init__(self, root: str | Path, *, index_only=False):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise RuntimeError('Trial research archive must be an isolated directory')
        self.index_only = index_only
        self.database = self.root / ('paper-index.sqlite' if index_only else '题目档案.sqlite')
        self.database.resolve(strict=True)
        if not index_only:
            self.documents_root = (self.root / '资料' / '论文').resolve(strict=True)
        with closing(self._db()) as db:
            db.execute('SELECT uid,paper_id,release_version,release_sha256,source_statement,source_sha256,'
                       'original_card,title,locator,source_status,edition FROM questions LIMIT 0').fetchone()
            db.execute('SELECT paper_id,title,authors,journal,year,doi FROM papers LIMIT 0').fetchone()
            db.execute('SELECT uid,doc_id,role,label,local_link,source_url FROM evidence LIMIT 0').fetchone()
            db.execute('SELECT doc_id,local_file,kind,sha256 FROM documents LIMIT 0').fetchone()
            if not index_only:
                db.execute('SELECT uid,skill,notes FROM prerequisites LIMIT 0').fetchone()

    def _db(self):
        db = sqlite3.connect(self.database.as_uri() + '?mode=ro', uri=True)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        return db

    @staticmethod
    def _release_projection(request: Request) -> dict[str, sqlite3.Row]:
        with _conn(request) as conn:
            conn.execute('BEGIN')
            if not may_read_candidates(conn, request):
                raise _unavailable()
            rows = conn.execute('''SELECT r.uid,r.version,r.review,e.content_sha,e.source_sha,e.title,e.markdown,
                    p.statement,m.rep_card,a.content_sha AS approval_sha
                FROM trial_releases r JOIN trial_editions e USING(uid,version)
                JOIN problems p ON p.problem_uid=r.uid JOIN research_meta m ON m.uid=r.uid
                LEFT JOIN trial_approvals a ON a.uid=r.uid AND a.version=r.version''').fetchall()
        return {row['uid']: row for row in rows
                if row['source_sha'] == digest(row['statement'])
                and row['content_sha'] == content_digest(row['title'], row['markdown'])
                and (row['review'] == 'pending' or row['approval_sha'] == row['content_sha'])}

    @staticmethod
    def _matches_release(question: sqlite3.Row, release: sqlite3.Row | None) -> bool:
        return bool(release is not None
                    and question['release_version'] == release['version']
                    and question['release_sha256'] == release['content_sha']
                    and question['source_sha256'] == release['source_sha']
                    and question['source_statement'] == release['statement']
                    and question['original_card'] == release['rep_card'])

    def _question(self, request: Request, uid: str):
        releases = self._release_projection(request)
        if uid not in releases:
            raise _unavailable()
        with closing(self._db()) as db:
            question = db.execute('''SELECT q.*,p.title AS paper_title,p.authors,p.journal,p.year,p.doi
                FROM questions q LEFT JOIN papers p ON p.paper_id=q.paper_id WHERE q.uid=?''', (uid,)).fetchone()
        if question is None or not self._matches_release(question, releases[uid]):
            raise _unavailable()
        return question, releases[uid]

    def _groups(self, request: Request) -> list[dict]:
        releases = self._release_projection(request)
        with closing(self._db()) as db:
            questions = db.execute('''SELECT q.*,p.title AS paper_title,p.authors,p.journal,p.year,p.doi
                FROM questions q JOIN papers p ON p.paper_id=q.paper_id ORDER BY q.seq''').fetchall()
        grouped = {}
        for question in questions:
            release = releases.get(question['uid'])
            if not self._matches_release(question, release):
                continue
            group = grouped.setdefault(question['paper_id'], {
                'paper_id': question['paper_id'], 'ref': document_ref(question['paper_id']),
                'title': question['paper_title'], 'authors': question['authors'],
                'journal': question['journal'], 'year': question['year'], 'doi': question['doi'],
                'field': question['field'], 'items': [],
            })
            group['items'].append({'uid': question['uid'], 'title': release['title'] if 'title' in release.keys()
                                   else question['release_title'], 'version': release['version'],
                                   'source_status': question['source_status'], 'locator': question['locator'],
                                   'field': question['field'], 'topic': question['topic'],
                                   'label': question['title']})
        for group in grouped.values():
            group['count'] = len(group['items'])
            group['catalog_href'] = '/problems?' + urlencode({'paper': group['title']})
        return list(grouped.values())

    def papers(self, request: Request) -> list[dict]:
        return self._groups(request)

    def paper(self, request: Request, reference: str) -> dict:
        paper_id = _document_id(reference)
        for group in self._groups(request):
            if group['paper_id'] == paper_id:
                return group
        raise _unavailable()

    def _binding(self, request: Request, uid: str, reference: str):
        question, release = self._question(request, uid)
        return question, release, self._document(uid, question, reference)

    def _document(self, uid, question, reference):
        doc_id = _document_id(reference)
        with closing(self._db()) as db:
            evidence = db.execute('''SELECT e.*,d.local_file,d.kind,d.sha256
                FROM evidence e JOIN documents d USING(doc_id) WHERE e.uid=? AND e.doc_id=?''',
                                  (uid, doc_id)).fetchone()
        if evidence is None:
            raise _unavailable()
        local_file, separator, fragment = evidence['local_link'].partition('#')
        if local_file != evidence['local_file']:
            raise _unavailable()
        item = dict(evidence)
        item['ref'] = reference
        item['question_locator'] = question['locator']
        item['page'] = None
        item['line_start'] = item['line_end'] = None
        if item['kind'] == 'PDF':
            match = _PAGE.fullmatch(fragment) if separator else None
            if match:
                item['page'] = int(match.group(1))
        elif item['kind'] == 'TeX' and item['role'] == '代表原文':
            match = _TEX_LINES.search(question['locator'])
            if match:
                item['line_start'] = int(match.group(1))
                item['line_end'] = int(match.group(2) or match.group(1))
        else:
            raise _unavailable()
        return item

    def _file(self, local_file: str) -> Path:
        if not isinstance(local_file, str) or '\\' in local_file or '\x00' in local_file:
            raise _unavailable()
        relative = PurePosixPath(local_file)
        if relative.is_absolute() or any(part in ('', '.', '..') for part in relative.parts):
            raise _unavailable()
        try:
            within_documents = relative.relative_to(PurePosixPath('资料/论文'))
            path = (self.documents_root / Path(*within_documents.parts)).resolve(strict=True)
            path.relative_to(self.documents_root)
        except (ValueError, OSError) as exc:
            raise _unavailable() from exc
        if not path.is_file():
            raise _unavailable()
        return path

    def _read(self, evidence: dict) -> bytes:
        if self.index_only:
            raise _unavailable()
        path = self._file(evidence['local_file'])
        try:
            with path.open('rb') as stream:
                content = stream.read(_MAX_DOCUMENT_BYTES + 1)
        except OSError as exc:
            raise _unavailable() from exc
        if (len(content) > _MAX_DOCUMENT_BYTES or not _SHA256.fullmatch(evidence['sha256'] or '')
                or hashlib.sha256(content).hexdigest() != evidence['sha256']):
            raise _unavailable()
        if evidence['kind'] == 'PDF' and not content.startswith(b'%PDF-'):
            raise _unavailable()
        if evidence['kind'] == 'TeX':
            try:
                content.decode('utf-8')
            except UnicodeDecodeError as exc:
                raise _unavailable() from exc
        return content

    def problem(self, request: Request, uid: str) -> dict:
        question, release = self._question(request, uid)
        if self.index_only:
            return {'index_only': True, 'paper_ref': document_ref(question['paper_id']), 'question': question}
        with closing(self._db()) as db:
            prerequisites = [dict(row) for row in db.execute(
                'SELECT skill,notes FROM prerequisites WHERE uid=? ORDER BY skill', (uid,))]
            rows = db.execute('''SELECT e.doc_id,e.role,e.label,e.local_link,e.source_url,d.local_file,d.kind,d.sha256
                FROM evidence e JOIN documents d USING(doc_id) WHERE e.uid=? ORDER BY e.role,e.doc_id''', (uid,)).fetchall()
        evidence = []
        for row in rows:
            reference = document_ref(row['doc_id'])
            try:
                _, _, item = self._binding(request, uid, reference)
                self._read(item)
                item['available'] = True
            except ApiError:
                item = dict(row)
                item['ref'] = reference
                item.update(page=None, line_start=None, line_end=None, available=False)
            item['read_href'] = f'/problems/{quote(uid, safe="")}/evidence/{reference}'
            evidence.append(item)
        return {
            'question': question, 'release': release, 'prerequisites': prerequisites, 'evidence': evidence,
            'paper_ref': document_ref(question['paper_id']),
        }

    def evidence_page(self, request: Request, uid: str, reference: str):
        question, release, evidence = self._binding(request, uid, reference)
        context = {'question': question, 'release': release, 'evidence': evidence,
                   'return_href': f'/problems/{quote(uid, safe="")}#problem-evidence'}
        try:
            content = self._read(evidence)
        except ApiError:
            response = _page(request, 'trial_evidence.html', {**context, 'unavailable': True, 'tex_lines': []})
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        if evidence['kind'] == 'PDF':
            return templates.TemplateResponse(request, 'pdf_preview.html', {
                'pdf_path': f'/problems/{quote(uid, safe="")}/evidence/{reference}/content',
                'pdf_name': evidence['label'], 'document_title': evidence['label'],
                'initial_page': evidence['page'] or 1, 'target_page': evidence['page'],
                'locator': question['locator'], 'return_href': context['return_href'],
            }, headers=_private_headers())
        lines = [{'number': number, 'text': text,
                  'target': bool(evidence['line_start'] and evidence['line_start'] <= number <= evidence['line_end'])}
                 for number, text in enumerate(content.decode('utf-8').splitlines(), 1)]
        response = _page(request, 'trial_evidence.html', {**context, 'unavailable': False, 'tex_lines': lines})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    def access(self, request: Request, uid: str, reference: str, bibliographic_only: bool = False) -> Response:
        """Recheck the exact binding; an existing safe fallback must remain readable."""
        _, _, evidence = self._binding(request, uid, reference)
        if not bibliographic_only:
            self._read(evidence)
        headers = _private_headers()
        headers['Cross-Origin-Resource-Policy'] = 'same-origin'
        return Response(status_code=204, headers=headers)

    def content(self, request: Request, uid: str, reference: str) -> Response:
        _, _, evidence = self._binding(request, uid, reference)
        content = self._read(evidence)
        media_type = 'application/pdf' if evidence['kind'] == 'PDF' else 'text/plain; charset=utf-8'
        filename = PurePosixPath(evidence['local_file']).name
        headers = _private_headers()
        headers['Content-Disposition'] = content_disposition(filename, media_type)
        headers['Cross-Origin-Resource-Policy'] = 'same-origin'
        return Response(content, media_type=media_type, headers=headers)


def install(app, archive: TrialResearchArchive) -> None:
    app.state.trial_research_archive = archive

    def lookup(request: Request, uid: str):
        try:
            return archive.problem(request, uid)
        except ApiError:
            return {'unavailable': True}

    app.state.lookup_trial_archive_problem = lookup

    from site_app.campus_papers import bibliography, library, reader
    from site_app.campus_progress import install as install_progress
    install_progress(app, archive)

    @app.get('/papers')
    def trial_papers(request: Request, q: str = '', field: str = '', year: str = '', export: str = ''):
        context = library(archive.papers(request), q, field, year)
        if export == 'ris':
            return bibliography(context['papers'])
        response = _page(request, 'trial_papers.html', context)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/papers/{reference}')
    def trial_paper(reference: str, request: Request, uid: str = ''):
        context = reader(archive, request, archive.paper(request, reference), uid)
        response = _page(request, 'trial_paper.html', context)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    if archive.index_only:
        return

    @app.get('/problems/{uid}/evidence/{reference}')
    def trial_evidence(uid: str, reference: str, request: Request):
        return archive.evidence_page(request, uid, reference)

    @app.get('/api/v1/problems/{uid}/evidence/{reference}/access')
    def trial_evidence_access(uid: str, reference: str, request: Request, bibliographic_only: bool = False):
        return archive.access(request, uid, reference, bibliographic_only)

    @app.get('/problems/{uid}/evidence/{reference}/content')
    def trial_evidence_content(uid: str, reference: str, request: Request):
        return archive.content(request, uid, reference)
