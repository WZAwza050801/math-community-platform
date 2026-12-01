// Consume the isolated API with the existing mini-program read model.
const assert = require('node:assert/strict');
const path = require('node:path');
const { discussionView } = require(path.resolve(__dirname, '../../../../community-mobile/miniprogram/utils/read_model'));

(async () => {
  const response = await fetch('http://127.0.0.1:18977/api/v1/discussions/102');
  assert.equal(response.status, 200);
  const data = await response.json();
  const sourcePost = data.posts.filter(post => post.sourceMarkdown.includes('$$also_literal$$')).at(-1);
  assert.ok(sourcePost);
  const view = discussionView(data);
  const post = view.posts.find(item => item.postNumber === sourcePost.postNumber);
  const code = post.contentBlocks.filter(block => block.type === 'code');
  assert.equal(code.length, 2);
  assert.ok(code[0].text.startsWith('\n'));
  assert.match(code[0].text, /\$\$literal\$\$/);
  assert.match(code[1].text, /\$\$also_literal\$\$/);
  assert.ok(post.contentBlocks.some(block => block.type === 'text' && block.text.includes('\\(x+1\\)')));
  if (process.argv[2]) {
    const fs = require('node:fs');
    const fixture = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
    assert.deepEqual(sourcePost.blocks, fixture.posts[0].blocks);
  }
  console.log(JSON.stringify({codeBlocks: code.length, codeDelimitersLiteral: true, inlineFormulaPresent: true}));
})().catch(error => { console.error(error); process.exitCode = 1; });
