const test = require('node:test');
const assert = require('node:assert/strict');

const discussion = {topic:{id:5,title:'合成讨论'},targetState:'visible',targetPostNumber:2,
  posts:[{postId:2,postNumber:2,sourceMarkdown:'合成正文',author:{handle:'author',nickname:'作者'}}],problemUids:[]};
const detail = {problem_id:'OP-000001',reviewed_version:1,identity:{title:'合成已批准题'},
  statements:{original:{text:'原文 \\(x+1\\)',latex:''},normalized:{text:'金额 $100 和 $200。\n\n$$x^2$$',latex:''},reader_summary:{one_sentence:'合成摘要'}},
  provenance:{source_urls:['https://example.invalid/source'],original_work:'合成来源',exact_citation:''},
  open_status:{status:'status_uncertain',confidence_level:'limited',last_checked_at:'',human_verified:false,evidence:[]},
  discussions:[{topicId:5,title:'合成讨论'}],projectionHash:'a'.repeat(64)};

function mount(path) {
  let definition; const requests=[],navigation=[];
  const app={globalData:{apiBase:'https://local.example',useFixture:false}};
  let session={token:null,user:null,generation:0};
  global.Page=value=>{definition=value};
  global.getApp=()=>app;
  global.getCurrentPages=()=>[{},{}];
  global.wx={getStorageSync:()=>JSON.stringify(session),
    request(options){requests.push(options)},
    navigateTo(options){navigation.push(options.url)},pageScrollTo(){},switchTab(){},setClipboardData(){}};
  delete require.cache[require.resolve(path)];require(path);
  const page=Object.assign({},definition,{data:{...definition.data},
    setData(value,done){Object.assign(this.data,value);if(done)done()}});
  return {page,requests,navigation,app,setSession:value=>{session=value}};
}
function resolve(requests,part,status,data) {
  const req=requests.find(x=>!x.done && x.url.includes(part));
  assert(req,`missing request ${part}`);req.done=true;req.success({statusCode:status,data});
}
async function tick(){await new Promise(resolve=>setImmediate(resolve))}

async function openDiscussion(env) {
  const task=env.page.onLoad({topicId:'5',postNumber:'2'});env.page.onShow();
  resolve(env.requests,'/api/v1/discussions/5?postNumber=2',200,discussion);
  await task;await tick();
}

test('discussion loads published association and opens its separate detail with floor context',async()=>{
  const env=mount('../pages/discussion/detail');await openDiscussion(env);
  resolve(env.requests,'/api/v1/discussions/5/published-problems?page=0',200,
    {items:[{problemId:'OP-000001',title:'合成已批准题'}],nextPage:null});await tick();
  assert.deepEqual(env.page.data.publishedLinks,[{problemId:'OP-000001',title:'合成已批准题'}]);
  env.page.openPublishedProblem({currentTarget:{dataset:{uid:'OP-000001'}}});
  assert.deepEqual(env.navigation,['/pages/published/detail?uid=OP-000001&topicId=5&postNumber=2']);
  env.page.onHide();env.page.openPublishedProblem({currentTarget:{dataset:{uid:'OP-000001'}}});
  assert.equal(env.navigation.length,1);
});

test('association pagination can pass an empty page without leaking a stale response',async()=>{
  const env=mount('../pages/discussion/detail');await openDiscussion(env);
  resolve(env.requests,'published-problems?page=0',200,{items:[],nextPage:1});await tick();
  assert.equal(env.page.data.publishedNextPage,1);
  const more=env.page.loadMorePublished();
  resolve(env.requests,'published-problems?page=1',200,{items:[{problemId:'OP-000001',title:'合成已批准题'}],nextPage:null});
  await more;assert.equal(env.page.data.publishedLinks.length,1);
  env.page.onHide();const next=env.page.onShow();
  assert.deepEqual(env.page.data.publishedLinks,[]);
  resolve(env.requests,'/api/v1/discussions/5?postNumber=2',200,discussion);await next;await tick();
  resolve(env.requests,'published-problems?page=0',404,{});await tick();
  assert.deepEqual(env.page.data.publishedLinks,[]);
});

test('late association response is discarded after hide, account change or invalid response',async()=>{
  for (const scenario of ['hide','account','malformed']) {
    const env=mount('../pages/discussion/detail');await openDiscussion(env);
    if (scenario==='hide') env.page.onHide();
    if (scenario==='account') env.setSession({token:'new',server:'https://local.example',generation:1,user:{forumUserId:'other'}});
    resolve(env.requests,'published-problems?page=0',200,scenario==='malformed'?
      {items:[{problemId:'../bad',title:'secret'}],nextPage:null}:
      {items:[{problemId:'OP-000001',title:'合成已批准题'}],nextPage:null});
    await tick();assert.deepEqual(env.page.data.publishedLinks,[]);
  }
});

test('published page shows validated snapshot, preserves floor and rechecks on return',async()=>{
  const env=mount('../pages/published/detail');
  const load=env.page.onLoad({uid:'OP-000001',topicId:'5',postNumber:'2'});env.page.onShow();
  resolve(env.requests,'/api/v1/published-problems/OP-000001',200,detail);await load;
  assert.equal(env.page.data.item.title,'合成已批准题');
  assert.equal(env.page.data.returnFloor.topicId,5);
  assert(env.page.data.item.statementBlocks.some(b=>b.type==='formula'));
  assert(env.page.data.item.statementBlocks.some(b=>b.text.includes('$100') && b.text.includes('$200')));
  env.page.openFloor();assert.equal(env.navigation[0],'/pages/discussion/detail?topicId=5&postNumber=2');
  env.page.onHide();const reload=env.page.onShow();assert.equal(env.page.data.item,null);
  resolve(env.requests,'/api/v1/published-problems/OP-000001',404,{});await reload;
  assert.equal(env.page.data.item,null);assert.match(env.page.data.message,/不可用|撤下/);
  env.page.openFloor();assert.equal(env.navigation.length,1);
});

test('published page rejects unlinked floor, malformed content and stale account response',async()=>{
  for (const scenario of ['unlinked','malformed','account']) {
    const env=mount('../pages/published/detail');
    const task=env.page.onLoad({uid:'OP-000001',topicId:'5',postNumber:'2'});env.page.onShow();
    if (scenario==='account') env.setSession({token:'new',server:'https://local.example',generation:1,user:{forumUserId:'other'}});
    resolve(env.requests,'/api/v1/published-problems/OP-000001',200,
      scenario==='unlinked'?{...detail,discussions:[]}:
      scenario==='malformed'?{...detail,problem_id:'OP-OTHER'}:detail);
    await task;
    if (scenario==='unlinked') assert.equal(env.page.data.returnFloor,null);
    else assert.equal(env.page.data.item,null);
    env.page.openFloor();assert.deepEqual(env.navigation,[]);
  }
});

test('separate LaTeX is rendered while the statement remains selectable', () => {
  const {snapshot}=require('../utils/published_catalog');
  const value=snapshot({...detail,statements:{...detail.statements,normalized:{text:'设函数满足以下条件',latex:'x^2+1'}}},'OP-000001');
  assert.equal(value.statement,'设函数满足以下条件');
  assert(value.supplementaryLatex.some(block=>block.type==='formula' && block.nodes));
});

test('copying a published statement preserves separately stored LaTeX and stops after hide',async()=>{
  const env=mount('../pages/published/detail');const copied=[];
  global.wx.setClipboardData=({data})=>copied.push(data);
  const task=env.page.onLoad({uid:'OP-000001'});env.page.onShow();
  resolve(env.requests,'/api/v1/published-problems/OP-000001',200,
    {...detail,statements:{...detail.statements,normalized:{text:'设 x 为整数',latex:'x'}}});
  await task;assert(env.page.data.item.supplementaryLatex.some(b=>b.type==='formula'));
  env.page.copyStatement();assert.deepEqual(copied,['设 x 为整数\n\n$$x$$']);
  env.page.onHide();env.page.copyStatement();assert.equal(copied.length,1);
});

test('an already delimited formula is not duplicated, but code and plain text do not hide a separate formula',()=>{
  const {snapshot}=require('../utils/published_catalog');
  function item(text,latex){return snapshot({...detail,statements:{...detail.statements,normalized:{text,latex}}},'OP-000001')}
  assert.equal(item('设 \\(x\\) 为整数','x').supplementaryLatex.length,0);
  assert.equal(item('$$ x $$','x').supplementaryLatex.length,0);
  assert.equal(item('$$ x $$','x').statementCopy,'$$ x $$');
  assert.equal(item('代码 `$$x$$`','x').statementCopy,'代码 `$$x$$`\n\n$$x$$');
  assert.equal(item('设 x 为整数','x').supplementaryLatex.length,1);
  assert.equal(item('代码 `$$x$$`','x').supplementaryLatex.length,1);
});
