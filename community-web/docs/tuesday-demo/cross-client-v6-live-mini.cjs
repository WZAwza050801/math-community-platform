const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../../..');
const data = JSON.parse(fs.readFileSync(path.join(root, '_scratch/l184-v6-cross-client-v1/live-v6-discussion.json'), 'utf8'));
const {discussionView} = require(path.join(root, 'community-mobile/miniprogram/utils/read_model'));
const view = discussionView(data);
const post = view.posts.find(item => item.postNumber === 2);
assert(post && post.quoteRef && post.quoteRef.state === 'visible');
assert.equal(post.quoteRef.topicId, 5);
assert.equal(post.quoteRef.postNumber, 1);
assert(post.sourceMarkdown.includes('【合成联验】引用回复'));
assert(!view.problemUids.includes('OP-000001'));
console.log(JSON.stringify({live_quote:'visible', original_topic:5, original_floor:1,
                            published_problem_backlink:'not_in_legacy_model'}));
