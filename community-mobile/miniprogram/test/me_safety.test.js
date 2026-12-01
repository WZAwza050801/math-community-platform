const assert = require('node:assert/strict');
const test = require('node:test');
function mount() {
  let definition, stored = { token:'a', server:'http://127.0.0.1:8000', generation:1,
    user:{forumUserId:'a',handle:'alice'}, drafts:{} }, server='http://127.0.0.1:8000';
  const requests=[], navigation=[];
  global.Page = x => { definition=x; }; global.getApp = () => ({globalData:{apiBase:server}});
  global.wx = { getStorageSync:()=>JSON.stringify(stored), setStorageSync:(_,v)=>{stored=JSON.parse(v);},
    request:o=>requests.push(o), navigateTo:o=>navigation.push(o.url) };
  const path=require.resolve('../pages/me/index');delete require.cache[path];require(path);
  const page=Object.assign({},definition,{displayOwner:`${server}\u0000a`,noticeVisible:true,
    data:{...definition.data,signedIn:true},setData(x){Object.assign(this.data,x);}});
  return {page,requests,navigation,get stored(){return stored},set stored(x){stored=x},set server(x){server=x}};
}
const respond=(r,body,status=200)=>r.success({statusCode:status,data:body});

test('personal feed and block list load independently and link only current feed items', async () => {
  const m=mount(); const pending=m.page.refreshSafety();
  respond(m.requests.find(x=>x.url.endsWith('/feed')),{items:[{id:102,title:'合成主题'}]});
  respond(m.requests.find(x=>x.url.endsWith('/blocks')),{items:[{handle:'lin-an',nickname:'林安'}]});
  await pending;
  assert.equal(m.page.data.feedState,'ready'); assert.equal(m.page.data.blocksState,'ready');
  assert.equal(m.page.data.feedItems[0].id,102); assert.equal(m.page.data.blockedUsers[0].handle,'lin-an');
  m.page.openFeedTopic({currentTarget:{dataset:{id:102}}});
  assert.equal(m.navigation[0],'/pages/discussion/detail?topicId=102&postNumber=1');
  m.page.openFeedTopic({currentTarget:{dataset:{id:103}}}); assert.equal(m.navigation.length,1);
});

test('old responses after account change or page hide do not reveal private lists', async () => {
  for (const change of ['account','server','hidden']) {
    const m=mount();const pending=m.page.refreshSafety();
    if(change==='account')m.stored={token:'b',server:'http://127.0.0.1:8000',generation:2,user:{forumUserId:'b'},drafts:{}};
    if(change==='server')m.server='http://127.0.0.1:8001';
    if(change==='hidden')m.page.onHide();
    for(const r of m.requests)respond(r,{items:[{id:102,title:'私人旧结果',handle:'lin-an',nickname:'旧名字'}]});
    await pending;assert.equal(m.page.data.feedItems.length,0);assert.equal(m.page.data.blockedUsers.length,0);
  }
});

test('a stale list cannot overwrite successful block and unblock refreshes', async () => {
  const m=mount();const old=m.page.refreshSafety();
  m.page.data.blockHandle='lin-an';const change=m.page.blockUser();
  const put=m.requests.find(x=>x.method==='PUT');respond(put,{handle:'lin-an',blocked:true});
  await new Promise(r=>setImmediate(r));
  const gets=m.requests.filter(x=>x.method==='GET');
  respond(gets[2],{items:[]});respond(gets[3],{items:[{handle:'lin-an',nickname:'林安'}]});
  await change;
  respond(gets[0],{items:[{id:102,title:'旧流'}]});respond(gets[1],{items:[]});await old;
  assert.deepEqual(m.page.data.feedItems,[]);assert.equal(m.page.data.blockedUsers[0].handle,'lin-an');
  const removal=m.page.unblockListed({currentTarget:{dataset:{handle:'lin-an'}}});
  respond(m.requests.find(x=>x.method==='DELETE'),{handle:'lin-an',blocked:false});
  await new Promise(r=>setImmediate(r));const next=m.requests.filter(x=>x.method==='GET');
  respond(next[4],{items:[{id:102,title:'恢复'}]});respond(next[5],{items:[]});await removal;
  assert.equal(m.page.data.feedItems[0].id,102);assert.deepEqual(m.page.data.blockedUsers,[]);
});

test('one failed or malformed read gives an error without stale private data', async () => {
  const m=mount();m.page.data.feedItems=[{id:5,title:'旧'}];const p=m.page.refreshSafety();
  respond(m.requests[0],{items:'invalid'});respond(m.requests[1],{items:[]});await p;
  assert.equal(m.page.data.feedState,'error');assert.deepEqual(m.page.data.feedItems,[]);assert.equal(m.page.data.blocksState,'ready');
});


test('expired session clears private safety data and ignores its other delayed response', async () => {
  const m=mount();const p=m.page.refreshSafety();
  respond(m.requests[0],{},401);await new Promise(r=>setImmediate(r));
  respond(m.requests[1],{items:[{handle:'lin-an',nickname:'私人'}]});await p;
  assert.equal(m.stored.token,null);assert.equal(m.page.data.signedIn,false);assert.deepEqual(m.page.data.blockedUsers,[]);
});

test('late block completion after leaving and returning triggers a fresh read', async () => {
  const m=mount();m.page.data.blockHandle='lin-an';const pending=m.page.blockUser();
  m.page.onHide();m.page.noticeVisible=true;
  const earlier=m.page.refreshSafety();
  respond(m.requests[1],{items:[{id:102,title:'旧个人流'}]});respond(m.requests[2],{items:[]});await earlier;
  respond(m.requests[0],{handle:'lin-an',blocked:true});await new Promise(r=>setImmediate(r));
  assert.equal(m.requests.length,5);
  respond(m.requests[3],{items:[]});respond(m.requests[4],{items:[{handle:'lin-an',nickname:'林安'}]});await pending;
  assert.deepEqual(m.page.data.feedItems,[]);assert.equal(m.page.data.blockedUsers[0].handle,'lin-an');
});


test('unreadable local session clears the safety lists and stops pending controls', async () => {
  const m=mount();m.page.data.blockHandle='lin-an';const pending=m.page.blockUser();
  global.wx.getStorageSync=()=>{throw new Error('storage unavailable')};
  respond(m.requests[0],{handle:'lin-an',blocked:true});await pending;
  assert.equal(m.page.data.changingBlock,false);assert.equal(m.page.data.feedState,'error');
  assert.deepEqual(m.page.data.feedItems,[]);assert.deepEqual(m.page.data.blockedUsers,[]);
  assert.match(m.page.data.message,/本机登录状态/);
});
