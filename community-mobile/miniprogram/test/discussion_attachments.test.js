const test = require('node:test');
const assert = require('node:assert/strict');
const demo = require('../fixtures/demo.json');

function setup() {
  let definition;
  let server = 'http://127.0.0.1:8000';
  let fixture = false;
  let response = JSON.parse(JSON.stringify(demo.discussion102));
  let deferNext = null;
  let session = null;
  const downloads = [];
  const images = [];
  const documents = [];
  global.Page = (value) => { definition = value; };
  global.getApp = () => ({ globalData: { apiBase: server, useFixture: fixture } });
  global.getCurrentPages = () => [{}, {}];
  global.wx = {
    getStorageSync: () => session ? JSON.stringify(session) : '',
    request(options) {
      if (deferNext) { const wait = deferNext; deferNext = null; wait(options); }
      else options.success({ statusCode: 200, data: response });
    },
    downloadFile(options) {
      downloads.push(options);
      options.success({ statusCode: 200, tempFilePath: 'wxfile://synthetic' });
    },
    getFileSystemManager() {
      return { getFileInfo(options) {
        const url = downloads[downloads.length - 1].url;
        const id = url.split('/').at(-2);
        const item = response.posts.flatMap(post => post.attachments || []).find(attachment => attachment.id === id);
        if (item) options.success({ size: item.size });
        else options.fail({ errMsg: 'missing fixture' });
      } };
    },
    previewImage(options) { images.push(options); },
    openDocument(options) { documents.push(options); },
    pageScrollTo() {}
  };
  const modulePath = require.resolve('../pages/discussion/detail');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, {
    data: { ...definition.data },
    setData(value, callback) { Object.assign(this.data, value); if (callback) callback(); }
  });
  return {
    page, downloads, images, documents,
    response(value) { response = value; },
    service(value) { server = value; },
    offline(value) { fixture = value; },
    session(value) { session = value; },
    defer(callback) { deferNext = callback; }
  };
}

function signedIn(token, owner, generation) {
  return { token, user: { forumUserId: owner, handle: owner }, generation, server: 'http://127.0.0.1:8000' };
}

test('signed-in reader sends credentials to the validated same-service attachment URL', async () => {
  const x = setup();
  x.session(signedIn('fixture-token-a', 'user-a', 1));
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  await x.page.openAttachment(event('demo-pdf-1'));
  assert.equal(x.downloads[0].header.Authorization, 'Bearer fixture-token-a');
  assert.equal(x.documents.length, 1);
});

test('account change during discussion read does not display the prior account response', async () => {
  const x = setup();
  x.session(signedIn('fixture-token-a', 'user-a', 1));
  let finish;
  x.defer((options) => { finish = options.success; });
  const pending = x.page.onLoad({ topicId: '102', postNumber: '3' });
  x.session(signedIn('fixture-token-b', 'user-b', 2));
  const sensitive = JSON.parse(JSON.stringify(demo.discussion102));
  sensitive.posts[0].sourceMarkdown = 'previous-account-private-content';
  finish({ statusCode: 200, data: sensitive });
  await pending;
  assert.equal(x.page.data.posts.length, 0);
  assert.doesNotMatch(JSON.stringify(x.page.data), /previous-account-private-content/);
  assert.match(x.page.data.message, /账号|会话/);
});

test('account change during attachment download cannot open the previous account file', async () => {
  const x = setup();
  x.session(signedIn('fixture-token-a', 'user-a', 1));
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  let finish;
  global.wx.downloadFile = (options) => { x.downloads.push(options); finish = options.success; };
  const pending = x.page.openAttachment(event('demo-pdf-1'));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(x.downloads[0].header.Authorization, 'Bearer fixture-token-a');
  x.session(signedIn('fixture-token-b', 'user-b', 2));
  finish({ statusCode: 200, tempFilePath: 'wxfile://synthetic' });
  await pending;
  assert.equal(x.documents.length, 0);
  assert.equal(x.page.data.posts.length, 0);
});

function event(id) { return { currentTarget: { dataset: { number: 3, id } } }; }

test('public image and PDF reopen from their own floor using the configured service', async () => {
  const x = setup();
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  const floor = x.page.data.posts.find((p) => p.postNumber === 3);
  assert.deepEqual(floor.attachments.map((a) => a.id), ['demo-image-1', 'demo-pdf-1']);
  await x.page.openAttachment(event('demo-image-1'));
  await x.page.openAttachment(event('demo-pdf-1'));
  assert.deepEqual(x.downloads.map((d) => d.url), [
    'http://127.0.0.1:8000/api/v1/attachments/demo-image-1/content',
    'http://127.0.0.1:8000/api/v1/attachments/demo-pdf-1/content'
  ]);
  assert.deepEqual(x.images[0].urls, ['wxfile://synthetic']);
  assert.equal(x.documents[0].filePath, 'wxfile://synthetic');
  assert.equal(x.documents[0].fileType, 'pdf');
  assert.equal(x.documents[0].showMenu, false);
  assert.equal(x.downloads[0].header, undefined);
});

test('withdrawal before opening refuses to download or invoke the native viewer', async () => {
  const x = setup();
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  const changed = JSON.parse(JSON.stringify(demo.discussion102));
  changed.posts.find((p) => p.postNumber === 3).attachments = [];
  x.response(changed);
  await x.page.openAttachment(event('demo-pdf-1'));
  assert.equal(x.downloads.length, 0);
  assert.equal(x.documents.length, 0);
  assert.match(x.page.data.notice, /撤下|不可用/);
});

test('external, mismatched, unknown or oversized attachment metadata is not actionable', async () => {
  const x = setup();
  const changed = JSON.parse(JSON.stringify(demo.discussion102));
  changed.posts.find((p) => p.postNumber === 3).attachments = [
    { id: 'external', name: '外部', mediaType: 'application/pdf', size: 10, contentPath: 'https://evil.example/file.pdf' },
    { id: 'different', name: '错误编号', mediaType: 'application/pdf', size: 10, contentPath: '/api/v1/attachments/other/content' },
    { id: 'large', name: '过大', mediaType: 'image/png', size: 20971521, contentPath: '/api/v1/attachments/large/content' },
    { id: 'wrong', name: '不支持', mediaType: 'text/html', size: 10, contentPath: '/api/v1/attachments/wrong/content' }
  ];
  x.response(changed);
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  assert.deepEqual(x.page.data.posts.find((p) => p.postNumber === 3).attachments, []);
  await x.page.openAttachment(event('external'));
  assert.equal(x.downloads.length, 0);
});

test('20 MiB images and PDF and DOCX remain available; other valid files have a clear fallback', async () => {
  const x = setup();
  const changed = JSON.parse(JSON.stringify(demo.discussion102));
  const make = (id, name, mediaType, size) => ({ id, name, mediaType, size,
    contentPath: `/api/v1/attachments/${id}/content` });
  changed.posts.find(p => p.postNumber === 3).attachments = [
    make('wide-image', '图.webp', 'image/webp', 20971520),
    make('large-pdf', '讲义.pdf', 'application/pdf', 20971520),
    make('docx-file', '论文.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 1024),
    make('tex-file', '证明.tex', 'text/plain', 1024),
    make('zip-file', '代码.zip', 'application/zip', 1024)
  ];
  x.response(changed);
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  assert.equal(x.page.data.posts.find(p => p.postNumber === 3).attachments.length, 5);
  await x.page.openAttachment(event('wide-image'));
  await x.page.openAttachment(event('large-pdf'));
  await x.page.openAttachment(event('docx-file'));
  assert.equal(x.images.length, 1);
  assert.deepEqual(x.documents.map(item => item.fileType), ['pdf', 'docx']);
  await x.page.openAttachment(event('tex-file'));
  assert.match(x.page.data.notice, /网页版/);
  assert.equal(x.downloads.length, 3);
});

test('downloaded byte count must match the rechecked attachment before opening', async () => {
  const x = setup();
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  const removed = [];
  global.wx.getFileSystemManager = () => ({ getFileInfo(options) { options.success({ size: 20971521 }); },
    unlink(options) { removed.push(options.filePath); } });
  await x.page.openAttachment(event('demo-pdf-1'));
  assert.equal(x.documents.length, 0);
  assert.match(x.page.data.notice, /大小|核对/);
  assert.deepEqual(removed, ['wxfile://synthetic']);
});

test('account change while validating downloaded bytes does not open the file', async () => {
  const x = setup();
  x.session(signedIn('fixture-token-a', 'user-a', 1));
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  let finish;
  const removed = [];
  global.wx.getFileSystemManager = () => ({ getFileInfo(options) { finish = options.success; },
    unlink(options) { removed.push(options.filePath); } });
  const pending = x.page.openAttachment(event('demo-pdf-1'));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(typeof finish, 'function');
  x.session(signedIn('fixture-token-b', 'user-b', 2));
  finish({ size: demo.discussion102.posts.find(p => p.postNumber === 3).attachments.find(a => a.id === 'demo-pdf-1').size });
  await pending;
  assert.equal(x.documents.length, 0);
  assert.equal(x.page.data.posts.length, 0);
  assert.deepEqual(removed, ['wxfile://synthetic']);
});

test('a late visibility check cannot open a file after leaving or changing services', async () => {
  for (const mode of ['hidden', 'server']) {
    const x = setup();
    await x.page.onLoad({ topicId: '102', postNumber: '3' });
    let finish;
    x.defer((options) => { finish = options.success; });
    const pending = x.page.openAttachment(event('demo-pdf-1'));
    await x.page.openAttachment(event('demo-pdf-1'));
    if (mode === 'hidden') x.page.onHide();
    else x.service('http://other');
    finish({ statusCode: 200, data: demo.discussion102 });
    await pending;
    assert.equal(x.downloads.length, 0);
    assert.equal(x.documents.length, 0);
    if (mode === 'server') {
      assert.equal(x.page.data.attachmentBusy, false);
      assert.equal(x.page.data.posts.length, 0);
      assert.match(x.page.data.message, /来源已变化/);
    }
  }
});

test('a mismatched discussion or floor response cannot authorize an attachment', async () => {
  for (const mode of ['topic', 'floor']) {
    const x = setup();
    await x.page.onLoad({ topicId: '102', postNumber: '3' });
    const changed = JSON.parse(JSON.stringify(demo.discussion102));
    if (mode === 'topic') changed.topic.id = 103;
    else changed.posts.find((p) => p.postNumber === 3).topicId = 103;
    x.response(changed);
    await x.page.openAttachment(event('demo-pdf-1'));
    assert.equal(x.downloads.length, 0);
  }
});

test('a downloaded file is not opened after the reader leaves the page', async () => {
  const x = setup();
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  let finish;
  global.wx.downloadFile = (options) => { finish = options.success; };
  const pending = x.page.openAttachment(event('demo-pdf-1'));
  await new Promise((resolve) => setImmediate(resolve));
  x.page.onHide();
  finish({ statusCode: 200, tempFilePath: 'wxfile://synthetic' });
  await pending;
  assert.equal(x.documents.length, 0);
});

test('offline fixture mode explains why attachment contents cannot be opened', async () => {
  const x = setup();
  x.offline(true);
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  await x.page.openAttachment(event('demo-image-1'));
  assert.equal(x.downloads.length, 0);
  assert.match(x.page.data.notice, /离线|连接网站/);
});

test('failed downloads and native preview errors give a retry message', async () => {
  const x = setup();
  await x.page.onLoad({ topicId: '102', postNumber: '3' });
  global.wx.downloadFile = ({ success }) => success({ statusCode: 404, tempFilePath: 'wxfile://error' });
  await x.page.openAttachment(event('demo-pdf-1'));
  assert.equal(x.documents.length, 0);
  assert.match(x.page.data.notice, /撤下|失败|重试/);
  global.wx.downloadFile = (options) => { x.downloads.push(options); options.success({ statusCode: 200, tempFilePath: 'wxfile://synthetic' }); };
  const fs = global.wx.getFileSystemManager();
  const removed = [];
  fs.unlink = ({ filePath }) => removed.push(filePath);
  global.wx.getFileSystemManager = () => fs;
  let viewerCalls = 0;
  global.wx.openDocument = ({ fail }) => { viewerCalls++; fail({ errMsg: 'no viewer' }); };
  await x.page.openAttachment(event('demo-pdf-1'));
  assert.equal(viewerCalls, 1);
  assert.deepEqual(removed, ['wxfile://synthetic']);
  assert.match(x.page.data.notice, /打开|预览|重试/);
});
