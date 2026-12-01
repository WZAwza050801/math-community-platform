// Read the actual isolated web API using the existing, unmodified mini-program model.
const assert = require('node:assert/strict');
const path = require('node:path');
const mini = path.resolve(__dirname, '../../../../community-mobile/miniprogram/utils');
const { discussionView } = require(path.join(mini, 'read_model.js'));
const { attachmentMode } = require(path.join(mini, 'attachments.js'));

(async () => {
  const base = 'http://127.0.0.1:18936';
  const names = ['proof.lean', 'proof.v', 'Proof.agda', 'Proof.thy', 'factor.sage', 'factor.wl', 'solver.f90', 'references.bib'];
  const results = [];
  for (const number of [13, 14, 15, 16]) {
    const response = await fetch(`${base}/api/v1/discussions/102?postNumber=${number}`);
    assert.equal(response.status, 200);
    const payload = await response.json();
    const floor = discussionView(payload).posts.find(post => post.postNumber === number);
    assert.ok(floor);
    assert.deepEqual(floor.attachments.map(file => file.name).sort(), [...names].sort());
    assert.ok(floor.attachments.every(file => file.mediaType === 'text/plain' && attachmentMode(file.mediaType) === null));
    for (const file of floor.attachments) {
      const download = await fetch(base + file.contentPath);
      assert.equal(download.status, 200);
      assert.equal((await download.arrayBuffer()).byteLength, file.size);
      assert.match(download.headers.get('content-disposition'), /^attachment;/);
    }
    results.push({post: number, names: floor.attachments.length, readableMetadata: true, downloadLengths: true, fallback: 'web download'});
  }
  process.stdout.write(JSON.stringify(results, null, 2) + '\n');
})().catch(error => { process.stderr.write(String(error.stack || error)); process.exitCode = 1; });
