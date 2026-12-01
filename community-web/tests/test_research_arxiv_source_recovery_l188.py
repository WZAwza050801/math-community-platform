import io
import json
import tarfile
import urllib.error

import pytest

from scripts.research_arxiv_source_recovery_l188 import cached_evidence, parse_metadata, recover, select_tex


def archive(entries):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz') as tar:
        for name, data, kind in entries:
            info = tarfile.TarInfo(name)
            if kind == 'symlink':
                info.type = tarfile.SYMTYPE
                info.linkname = '../outside'
                tar.addfile(info)
            else:
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def test_selects_unique_main_source_without_extracting_files():
    main = b'\\documentclass{article}\n\\begin{document}Text\\end{document}'
    result = select_tex(archive([('main.tex', main, 'file'), ('refs.bbl', b'refs', 'file')]))
    assert result == ('main.tex', main)


def test_rejects_ambiguous_or_unsafe_archives():
    main = b'\\documentclass{article}\n\\begin{document}x'
    with pytest.raises(ValueError):
        select_tex(archive([('../main.tex', main, 'file')]))
    with pytest.raises(ValueError):
        select_tex(archive([('main.tex', main, 'file'), ('alias.tex', b'', 'symlink')]))
    with pytest.raises(ValueError):
        select_tex(archive([('a.tex', main, 'file'), ('b.tex', main, 'file')]))


def test_metadata_requires_unique_matching_versioned_entries():
    xml = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1509.06724v4</id><updated>2017-08-21T11:33:47Z</updated></entry></feed>'''
    assert parse_metadata(xml, {'1509.06724'})['1509.06724']['version'] == 4
    with pytest.raises(ValueError):
        parse_metadata(xml, {'1509.06724', '0710.4778'})
    with pytest.raises(ValueError):
        parse_metadata(xml.replace(b'v4', b''), {'1509.06724'})


def test_recovered_source_keeps_version_evidence_and_detects_tampering(tmp_path, monkeypatch):
    xml = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1509.06724v4</id><updated>2017-08-21T11:33:47Z</updated></entry></feed>'''
    main = b'\\documentclass{article}\n\\begin{document}Text\\end{document}'
    payload = archive([('main.tex', main, 'file')])
    metadata, ids, output = tmp_path/'metadata.xml', tmp_path/'ids.json', tmp_path/'cache'
    metadata.write_bytes(xml); ids.write_text(json.dumps(['1509.06724']), encoding='utf-8')

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def geturl(self): return 'https://arxiv.org/src/1509.06724v4'
        def read(self, limit): return payload

    monkeypatch.setattr('urllib.request.urlopen', lambda *args, **kwargs: Response())
    assert recover(metadata, ids, output)['results'][0]['status'] == 'ready'
    tex = output/'1509.06724.tex'
    evidence = cached_evidence(tex, '1509.06724')
    assert evidence['version'] == 4 and evidence['member'] == 'main.tex'
    tex.write_bytes(main + b'changed')
    with pytest.raises(ValueError):
        cached_evidence(tex, '1509.06724')


def test_recovery_stops_after_http_rate_limit(tmp_path, monkeypatch):
    ids = ['1509.06724', '0710.4778', '2206.01786']
    entries = ''.join(f'<entry><id>http://arxiv.org/abs/{name}v1</id><updated>2024-01-01T00:00:00Z</updated></entry>' for name in ids)
    metadata, selected, output = tmp_path/'metadata.xml', tmp_path/'ids.json', tmp_path/'cache'
    metadata.write_text('<feed xmlns="http://www.w3.org/2005/Atom">'+entries+'</feed>',encoding='utf8')
    selected.write_text(json.dumps(ids),encoding='utf8')
    calls = []
    def rate_limit(request, **_):
        calls.append(request.full_url)
        raise urllib.error.HTTPError(request.full_url, 429, 'rate limited', {}, None)
    monkeypatch.setattr('urllib.request.urlopen', rate_limit)
    result = recover(metadata,selected,output)
    assert len(calls)==1 and result['results'][0]['reason']=='HTTP-429'
    assert result['unattempted']==ids[1:]
    assert not list(output.glob('*.archive'))
