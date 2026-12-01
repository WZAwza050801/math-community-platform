const test = require('node:test');
const assert = require('node:assert/strict');
const { discussionView } = require('../../community-mobile/miniprogram/utils/read_model');

test('existing mini program displays the server emoji fallback as text', () => {
  const view = discussionView({posts: [{postNumber: 3, sourceMarkdown: ':emoji[proof-monster-laugh]:', blocks: [
    {type: 'paragraph', inlines: [{type: 'text', text: '[证明小怪兽开心大笑]', emojiId: 'proof-monster-laugh'}]}
  ]}]});
  assert.equal(view.posts[0].contentBlocks[0].text, '[证明小怪兽开心大笑]');
});
