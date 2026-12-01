// Isolated integration fixture: real HTTP and bytes, mocked WeChat native viewer.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const crypto = require('node:crypto');
const base = 'http://127.0.0.1:18981';
async function json(url, options = {}) {
  const response = await fetch(base + url, options);
  const body = await response.json();
  assert.equal(response.status, 200, JSON.stringify(body));
  return body;
}
async function main() {
  const run = crypto.randomBytes(8).toString('hex');
  const login = await json('/api/v1/auth/login', {method: 'POST', headers: {'content-type': 'application/json'},
    body: JSON.stringify({email: 'lin.an@campus.example', password: 'fixture-password'})});
  const token = login.token, headers = {authorization: `Bearer ${token}`};
  const bytes = Buffer.alloc(20 * 1024 * 1024, 0x61);
  bytes.write('%PDF-1.7\n%', 0, 'ascii');
  bytes.write('\n%%EOF\n', bytes.length - 7, 'ascii');
  const upload = await json(`/api/v1/me/file-drafts/l184-mini-pdf-${run}?name=boundary.pdf`, {
    method: 'POST', headers: {...headers, 'content-type': 'application/octet-stream'}, body: bytes});
  const docx = fs.readFileSync(path.join(process.env.TEMP, 'community-l184-real-documents-v1', 'thesis-from-git.docx'));
  assert.equal(crypto.createHash('sha256').update(docx).digest('hex'), 'a4a5e65eb4d89045f267918978abda2b3992f695c6c2f794a1763cec848ca48a');
  const uploadDocx = await json(`/api/v1/me/file-drafts/l184-mini-docx-${run}?name=thesis.docx`, {
    method: 'POST', headers: {...headers, 'content-type': 'application/octet-stream'}, body: docx});
  const post = await json('/api/v1/discussions/102/replies', {method: 'POST',
    headers: {...headers, 'content-type': 'application/json'},
    body: JSON.stringify({sourceMarkdown: '公开前文 [replyview]受限附件[/replyview]',
      intentId: `l184-mini-post-${run}`, attachmentIds: [upload.attachmentId, uploadDocx.attachmentId]})});
  const guest = await json(`/api/v1/discussions/102?postNumber=${post.postNumber}`);
  const hidden = guest.posts.find(item => item.postNumber === post.postNumber);
  assert.deepEqual(hidden.attachments, []);
  assert.equal((await fetch(`${base}/api/v1/attachments/${upload.attachmentId}/content`)).status, 404);

  let definition, downloaded, opened;
  global.Page = value => { definition = value; };
  global.getApp = () => ({globalData: {apiBase: base, useFixture: false}});
  global.getCurrentPages = () => [{}, {}];
  global.wx = {
    getStorageSync: () => JSON.stringify({token, user: login.user, generation: 1, server: base}),
    request(options) {
      fetch(options.url, {method: options.method, headers: options.header})
        .then(async response => options.success({statusCode: response.status, data: await response.json()}))
        .catch(options.fail);
    },
    downloadFile(options) {
      assert.equal(options.header.Authorization, `Bearer ${token}`);
      fetch(options.url, {headers: options.header}).then(async response => {
        downloaded = Buffer.from(await response.arrayBuffer());
        options.success({statusCode: response.status, tempFilePath: 'wxfile://isolated'});
      }).catch(options.fail);
    },
    getFileSystemManager: () => ({getFileInfo(options) { options.success({size: downloaded.length}); }}),
    openDocument(options) { opened = options; },
    previewImage() { throw new Error('PDF should not open as image'); },
    pageScrollTo() {}
  };
  const modulePath = path.resolve(__dirname, '../../../../community-mobile/miniprogram/pages/discussion/detail.js');
  delete require.cache[require.resolve(modulePath)];
  require(modulePath);
  const page = Object.assign({}, definition, {data: {...definition.data},
    setData(next, done) { Object.assign(this.data, next); if (done) done(); }});
  await page.onLoad({topicId: '102', postNumber: String(post.postNumber)});
  const floor = page.data.posts.find(item => item.postNumber === post.postNumber);
  assert.equal(floor.attachments.find(item => item.id === upload.attachmentId).size, bytes.length);
  await page.openAttachment({currentTarget: {dataset: {number: post.postNumber, id: upload.attachmentId}}});
  assert.ok(downloaded.equals(bytes));
  assert.equal(opened.fileType, 'pdf');
  assert.equal(opened.showMenu, false);
  await page.openAttachment({currentTarget: {dataset: {number: post.postNumber, id: uploadDocx.attachmentId}}});
  assert.ok(downloaded.equals(docx));
  assert.equal(opened.fileType, 'docx');
  assert.equal(opened.showMenu, false);
  page.onUnload();
  console.log(JSON.stringify({bytes: bytes.length, guestAttachment404: true, guestMetadataHidden: true,
    authorDownload: true, exactBytes: true, realDocxBytes: docx.length, nativeViewer: 'mocked'}));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
