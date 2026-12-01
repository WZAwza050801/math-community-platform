const assert=require('node:assert/strict');
const test=require('node:test');
function mount(){let definition,stored={token:'a',server:'http://127.0.0.1:8000',generation:1,user:{forumUserId:'a',handle:'alice'},drafts:{}},server='http://127.0.0.1:8000';const requests=[],navigation=[];
 global.Page=x=>{definition=x};global.getApp=()=>({globalData:{apiBase:server}});global.wx={getStorageSync:()=>JSON.stringify(stored),setStorageSync:(_,v)=>{stored=JSON.parse(v)},request:o=>requests.push(o),navigateTo:o=>navigation.push(o.url)};
 const path=require.resolve('../pages/me/index');delete require.cache[path];require(path);
 const page=Object.assign({},definition,{displayOwner:`${server}\u0000a`,noticeVisible:true,data:{...definition.data,signedIn:true},setData(x){Object.assign(this.data,x)}});
 return {page,requests,navigation,get stored(){return stored},set stored(x){stored=x},set server(x){server=x}}}
const reply=(r,data,status=200)=>r.success({statusCode:status,data});

test('own report list shows generic status and returns to its floor',async()=>{const m=mount();const p=m.page.refreshReports();reply(m.requests[0],{items:[{reportId:'rep-1234',topicId:102,postNumber:3,status:'processing',note:'不应保留的附加字段'},{reportId:'rep-5678',topicId:103,postNumber:1,status:'processed'}]});await p;
 assert.equal(m.page.data.reportsState,'ready');assert.equal(m.page.data.myReports[0].note,undefined);assert.deepEqual(m.page.data.myReports.map(x=>x.statusLabel),['处理中','已处理']);
 m.page.openReport({currentTarget:{dataset:{id:'rep-1234'}}});assert.equal(m.navigation[0],'/pages/discussion/detail?topicId=102&postNumber=3');
 m.page.openReport({currentTarget:{dataset:{id:'rep-not-present'}}});assert.equal(m.navigation.length,1);
});
test('old report results cannot appear after account, service or visibility changes',async()=>{for(const mode of ['account','server','hidden']){const m=mount();const p=m.page.refreshReports();if(mode==='account')m.stored={token:'b',server:'http://127.0.0.1:8000',generation:2,user:{forumUserId:'b'},drafts:{}};if(mode==='server')m.server='http://127.0.0.1:8001';if(mode==='hidden')m.page.onHide();reply(m.requests[0],{items:[{reportId:'rep-old',topicId:102,postNumber:3,status:'processing'}]});await p;assert.deepEqual(m.page.data.myReports,[])}});
test('invalid result or expired login clears private report records',async()=>{for(const mode of ['invalid','expired']){const m=mount();m.page.data.myReports=[{reportId:'rep-old'}];const p=m.page.refreshReports();reply(m.requests[0],mode==='invalid'?{items:[{reportId:'bad',topicId:-1}]}:{},mode==='expired'?401:200);await p;assert.deepEqual(m.page.data.myReports,[]);if(mode==='invalid')assert.equal(m.page.data.reportsState,'error');else assert.equal(m.stored.token,null)}});
