const test = require('node:test');
const assert = require('node:assert/strict');
const { contentLink } = require('../utils/content_links');
const { discussionView } = require('../utils/read_model');

test('content links allow supported public targets and reject unsafe routes', () => {
  assert.deepEqual(contentLink('/problems/Q-A'), { kind: 'problem', id: 'Q-A' });
  assert.deepEqual(contentLink('/sources/source-01'), { kind: 'source', id: 'source-01' });
  assert.deepEqual(contentLink('/news/news-demo-01'), { kind: 'news', id: 'news-demo-01' });
  assert.deepEqual(contentLink('/discussions/102?postNumber=3#post-3'), { kind: 'discussion', topicId: 102, postNumber: 3 });
  assert.deepEqual(contentLink('/discussions/102'), { kind: 'discussion', topicId: 102, postNumber: 1 });
  assert.deepEqual(contentLink('https://example.org/paper'), { kind: 'copy', href: 'https://example.org/paper' });
  for (const href of ['javascript:alert(1)', '//evil.example/x', '/sources/../secret', '/discussions/102?postNumber=3#post-4',
    '/discussions/9007199254740992#post-1', 'https://good.example@evil.example/x', 'https://example.org/\\evil']) {
    assert.equal(contentLink(href), null, href);
  }
});

test('only supported links gain actions in server structured paragraphs', () => {
  const view = discussionView({posts: [{postNumber: 3, sourceMarkdown: '原文', blocks: [
    {type: 'paragraph', inlines: [
      {type: 'link', text: '来源', href: '/sources/source-01'},
      {type: 'link', text: '不安全', href: 'javascript:alert(1)'},
      {type: 'link', text: '论文', href: 'https://example.org/paper'}
    ]}
  ]}]});
  assert.deepEqual(view.posts[0].contentBlocks[0].links.map((item) => item.title), ['来源', '论文']);
});

test('bare URLs appear once while labeled links retain their target and action', () => {
  const direct = 'https://github.com/discourse/discourse';
  const chinese = 'https://example.org/数学';
  const encoded = 'https://example.org/%E6%95%B0%E5%AD%A6';
  const inlines = [
    {type: 'link', text: direct, href: direct}, {type: 'text', text: ' '},
    {type: 'link', text: chinese, href: encoded}, {type: 'text', text: ' '},
    {type: 'link', text: '论文', href: 'https://example.org/paper'}, {type: 'text', text: ' '},
    {type: 'link', text: '格式错误', href: 'https://example.org/%ZZ'}
  ];
  const view = discussionView({posts: [{postNumber: 3, sourceMarkdown: '原文', blocks: [{type: 'paragraph', inlines}]}]});
  const block = view.posts[0].contentBlocks[0];
  assert.equal(block.text, `${direct} ${chinese} 论文 (https://example.org/paper) 格式错误 (https://example.org/%ZZ)`);
  assert.ok(block.links.some((link) => link.href === direct && link.actionLabel === '复制链接：'));
  assert.ok(block.links.some((link) => link.href === encoded && link.actionLabel === '复制链接：'));
});

test('media metadata remains readable as public links in the existing client', () => {
  const inlines = [
    {type: 'link', text: '图片', href: 'https://example.org/a.png', media: 'image'},
    {type: 'link', text: '视频', href: 'https://example.org/a.mp4', media: 'video'},
    {type: 'link', text: 'B站视频 BV1CAxaeHEeH 第 2 P', href: 'https://www.bilibili.com/video/BV1CAxaeHEeH?p=2', media: 'bili'}
  ];
  const view = discussionView({posts: [{postNumber: 3, sourceMarkdown: '原文', blocks: [{type: 'paragraph', inlines}]}]});
  const block = view.posts[0].contentBlocks[0];
  assert.equal(block.links.length, 3);
  assert.match(block.text, /BV1CAxaeHEeH 第 2 P/);
  assert.equal(block.links[2].href, 'https://www.bilibili.com/video/BV1CAxaeHEeH?p=2');
});
