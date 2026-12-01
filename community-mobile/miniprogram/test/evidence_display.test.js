const test = require('node:test');
const assert = require('node:assert/strict');
const demo = require('../fixtures/demo.json');
const { problemView } = require('../utils/read_model');

test('floor source version warnings stay visible with the evidence', () => {
  const events = problemView({events: ['changed', 'unverified', 'unavailable', 'valid'].map((sourceVersionState, i) =>
    ({id: `V${i}`, sourceVersionState}))}).item.events;
  assert.match(events[0].sourceVersionText, /版本已变化/);
  assert.match(events[1].sourceVersionText, /版本未记录/);
  assert.match(events[2].sourceVersionText, /目前无法核对/);
  assert.equal(events[3].sourceVersionText, '');
});

test('overall decision shows only the server-provided basis and availability', () => {
  const events = problemView({events: [
    {id: 'D1', type: 'overall_verification', basisState: 'valid', basisEventIds: ['E5', 'E6']},
    {id: 'D2', type: 'overall_verification', basisState: 'unavailable', basisEventIds: []},
    {id: 'D3', type: 'overall_verification', basisState: 'not_recorded', basisEventIds: []},
    {id: 'D4', type: 'overall_verification'}
  ]}).item.events;
  assert.equal(events[0].basisText, '总体核验依据：E5、E6');
  assert.equal(events[1].basisText, '总体核验依据目前不可用或已失效。');
  assert.equal(events[2].basisText, '此总体核验记录未关联可追溯的依据。');
  assert.equal(events[3].basisText, '');
});

test('event view preserves the special-case scope, verification, source and later retraction', () => {
  const view = problemView(demo.problemQA);
  assert.equal(view.item.overallStatus, 'pending_verification');
  const e1 = view.item.events.find((event) => event.id === 'E1');
  const e2 = view.item.events.find((event) => event.id === 'E2');
  const e3 = view.item.events.find((event) => event.id === 'E3');
  assert.equal(e1.typeLabel, '作者主张');
  assert.equal(e1.verificationStatusLabel, '已提交，待核验');
  assert.equal(e1.datePrecisionLabel, '年份');
  assert.equal(e2.scopeLabel, '特例');
  assert.equal(e2.verificationStatusLabel, '已接纳');
  assert.equal(e2.sourceTitle, '特例说明');
  assert.equal(e2.sourceTarget, '/pages/source/index?id=source-02');
  assert.equal(e2.supersededByText, 'E3');
  assert.equal(e3.typeLabel, '撤回');
  assert.equal(e3.supersedesId, 'E2');
});

test('only supported internal sources become mini program routes', () => {
  const item = { events: [
    { id: 'E1', scope: 'unknown', verificationStatus: 'unknown', sourceHref: 'javascript:alert(1)' },
    { id: 'E2', sourceHref: '/discussions/102#post-3' },
    { id: 'E3', sourceHref: 'https://example.test/paper' }
  ] };
  const events = problemView(item).item.events;
  assert.equal(events[0].sourceTarget, '');
  assert.match(events[0].verificationStatusLabel, /未识别/);
  assert.equal(events[1].sourceTarget, '/pages/discussion/detail?topicId=102&postNumber=3');
  assert.equal(events[2].sourceTarget, '');
});

test('the chosen evidence opens its own source, not the parent problem source', () => {
  let pageDefinition;
  let opened = '';
  global.Page = (page) => { pageDefinition = page; };
  global.wx = { navigateTo({ url }) { opened = url; } };
  const modulePath = require.resolve('../pages/problems/detail');
  delete require.cache[modulePath];
  require(modulePath);
  pageDefinition.openEventSource.call(
    { data: { item: problemView(demo.problemQA).item } },
    { currentTarget: { dataset: { id: 'E2' } } }
  );
  assert.equal(opened, '/pages/source/index?id=source-02');
});

test('offline fixture can read the special-case evidence source', async () => {
  let definition;
  global.getApp = () => ({ globalData: { useFixture: true } });
  global.Page = (value) => { definition = value; };
  const modulePath = require.resolve('../pages/source/index');
  delete require.cache[modulePath];
  require(modulePath);
  const page = Object.assign({}, definition, { data: { ...definition.data }, setData(value) { Object.assign(this.data, value); } });
  await page.onLoad({ id: 'source-02' });
  assert.equal(page.data.source.id, 'source-02');
  assert.equal(page.data.source.problemUid, 'Q-B');
  assert.equal(page.data.source.locator, '第 1 节');
});
