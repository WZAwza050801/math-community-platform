"""Room files must follow current space visibility, even for direct links."""
from contextlib import closing
from io import BytesIO
from zipfile import ZipFile

from PIL import Image

from site_app import space_files
from site_app.db import connect
from test_campus_social import post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def upload(c, room, name='讨论.md', data=b'## Proof\n\n$x^2$', who='member', csrf=None):
    c.cookies.set('session',who)
    return c.post(room+'/files', data=dict(csrf=csrf or who),
                  files={'file':(name,data,'application/octet-stream')}, follow_redirects=False)


def send(c, who, path, action, revision='1', **values):
    c.cookies.set('session',who)
    return c.post(path,data=dict(csrf=who,action=action,revision=revision,**values),follow_redirects=False)


def test_members_only_files_and_links(editions):
    c, out = editions
    room = pair(c)
    folder = room+'/files'
    assert folder in visit(c,'member',room).text
    listing = visit(c,'peer',folder).text
    assert '这里还没有文件' in listing and 'data-private-owner="peer"' in listing
    assert upload(c,room,who='staff').status_code == 404
    assert upload(c,room,csrf='peer').status_code == 403
    new = upload(c,room)
    assert new.status_code == 303, new.text[:150]
    path = new.headers['location']
    item = visit(c,'peer',path)
    assert 'data-private-owner="peer"' in item.text
    assert 'formula-src' in item.text and '讨论.md' in item.text
    assert 'data-file-form' not in item.text and '重命名' not in item.text
    assert '重命名' in visit(c,'member',path).text
    assert 'no-store' in item.headers['cache-control']
    assert visit(c,'peer',path+'/check').json()['handle']=='peer'
    download = visit(c,'peer',path+'/download')
    assert download.content==b'## Proof\n\n$x^2$'
    assert download.headers['content-disposition'].startswith('attachment;')
    assert download.headers['x-content-type-options']=='nosniff'
    assert 'no-store' in download.headers['cache-control']
    assert visit(c,'peer',path+'/image').status_code==404
    other = create_space(c)
    for suffix in ('','/download','/check'):
        assert visit(c,'member',path.replace(room,other)+suffix).status_code==404
    assert post(c,'member','remove',path=room).status_code==303
    for dest in (folder,path,path+'/check',path+'/download'):
        assert visit(c,'peer',dest).status_code==404
    assert post(c,'member','dissolve',path=room).status_code==303
    with closing(connect(out/'index.sqlite')) as db:
        assert not db.execute('SELECT * FROM room_files').fetchall()


def test_file_management_owner_author_and_stale_writes(editions):
    c, _ = editions
    room = pair(c)
    path = upload(c,room).headers['location']
    assert send(c,'peer',path,'delete',confirm='yes').status_code==403
    assert send(c,'peer',path,'rename',stem='no').status_code==403
    assert send(c,'member',path,'delete').status_code==422
    mine = upload(c,room,'my.tex',b'a+b',who='peer').headers['location']
    assert send(c,'peer',mine,'rename',stem='积分').status_code==303
    assert '积分.tex' in visit(c,'member',mine).text
    assert send(c,'member',mine,'delete',confirm='yes').status_code==409
    assert send(c,'member',mine,'rename',revision='2',stem='../escape').status_code==422
    assert send(c,'member',mine,'delete',revision='2',confirm='yes').status_code==303
    assert visit(c,'peer',mine+'/download').status_code==404
    assert visit(c,'peer',path).status_code==200


def test_content_validation_and_room_limits(editions,monkeypatch):
    c, _ = editions
    room = pair(c)
    for name,data,status in [('bad.exe',b'a',415),('a.png',b'bad',422),('a.pdf',b'fake',422),
                             ('a.txt',b'',422),('../a.md',b'test',422),('a.md',b'abc\x00',422)]:
        assert upload(c,room,name,data).status_code==status, name
    monkeypatch.setattr(space_files,'ROOM_BYTES',9)
    assert upload(c,room,'one.txt',b'12345').status_code==303
    assert upload(c,room,'ONe.txt',b'xx').status_code==409
    assert upload(c,room,'two.txt',b'12345').status_code==409
    monkeypatch.setattr(space_files,'ROOM_COUNT',1)
    assert upload(c,room,'two.txt',b'1').status_code==409


def test_pdf_image_and_text_preview(editions):
    c, _ = editions
    room = pair(c)
    pic = BytesIO()
    Image.new('RGB',(120,60),'navy').save(pic,format='PNG')
    image = upload(c,room,'one.png',pic.getvalue()).headers['location']
    assert image+'/image' in visit(c,'peer',image).text
    assert visit(c,'peer',image+'/image').headers['content-type']=='image/png'
    assert visit(c,'staff',image+'/image').status_code==404
    pdf = BytesIO()
    Image.new('RGB',(120,60),'white').save(pdf,format='PDF')
    book = upload(c,room,'paper.pdf',pdf.getvalue()).headers['location']
    assert 'data-pdf-url="'+book+'/download"' in visit(c,'peer',book).text
    assert visit(c,'member',book+'/download').content==pdf.getvalue()
    assert visit(c,'member',book+'/image').status_code==404
    raw = '<script>bad()</script>\n![test](https://example.invalid/pic.png)'
    path = upload(c,room,'script.md',raw.encode()).headers['location']
    html = visit(c,'peer',path).text
    assert '<script>bad()' not in html and '<img src="https://example.invalid/' not in html
    text = upload(c,room,'long.txt',('几何'*9000).encode('gb18030')).headers['location']
    view = visit(c,'peer',text).text
    assert '几何' in view and '16000 字' in view
    assert post(c,'member','remove',path=room).status_code==303
    assert visit(c,'peer',image+'/image').status_code==404


def test_archive_preview_and_search(editions,monkeypatch):
    c, _ = editions
    room = pair(c)
    buf = BytesIO()
    with ZipFile(buf,'w') as z:
        z.writestr('drafts/proof.tex','x')
    archive = upload(c,room,'原稿.zip',buf.getvalue()).headers['location']
    assert 'drafts/proof.tex' in visit(c,'peer',archive).text
    doc = BytesIO()
    with ZipFile(doc,'w') as z:
        z.writestr('[Content_Types].xml','')
        z.writestr('_rels/.rels','')
        z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>公式编号</w:t></w:r></w:p></w:document>')
    path = upload(c,room,'paper.docx',doc.getvalue(),who='peer').headers['location']
    assert '公式编号' in visit(c,'member',path).text
    folder = room+'/files'
    for query in ('?mine=1','?kind=docx','?q=PAPER','?q=@peer'):
        page = visit(c,'peer',folder+query).text
        assert 'paper.docx' in page and '原稿.zip' not in page
    monkeypatch.setattr(space_files,'PAGE',1)
    page = visit(c,'member',folder).text
    assert '下一页' in page and 'paper.docx' in page
    assert '原稿.zip' in visit(c,'member',folder+'?page=2').text
    assert visit(c,'peer',folder+'?kind=bogus').status_code==422
