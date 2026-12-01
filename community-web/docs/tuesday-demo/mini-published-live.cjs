const fs=require('node:fs');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.5:18969';
const password=JSON.parse(fs.readFileSync(path.join(process.env.LOCALAPPDATA,'MathCommunityDemo','L184-guarded-demo-v6','local-credentials.json'),'utf8')).password;
const mobile=path.resolve('community-mobile/miniprogram');
(async()=>{
  const login=await fetch(base+'/api/v1/auth/login',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({email:'demo-reader@example.invalid',password})});
  assert.equal(login.status,200);const cookie=login.headers.get('set-cookie').split(';')[0];let definition;const navigation=[];
  global.Page=x=>{definition=x};global.getApp=()=>({globalData:{apiBase:base,useFixture:false}});global.getCurrentPages=()=>[{},{}];
  global.wx={getStorageSync:()=>'',pageScrollTo(){},navigateTo(x){navigation.push(x.url)},switchTab(){},setClipboardData(){},
    request(o){fetch(o.url,{method:o.method,headers:{...o.header,cookie},body:o.data?JSON.stringify(o.data):undefined}).then(async r=>o.success({statusCode:r.status,data:await r.json()})).catch(e=>o.fail(e))}};
  function mount(module){delete require.cache[require.resolve(module)];require(module);return Object.assign({},definition,{data:{...definition.data},setData(v,cb){Object.assign(this.data,v);if(cb)cb()}})}
  const discussion=mount(path.join(mobile,'pages/discussion/detail'));await discussion.onLoad({topicId:'5',postNumber:'2'});discussion.onShow();
  for(let i=0;i<100&&discussion.data.publishedBusy;i++)await new Promise(r=>setTimeout(r,20));
  assert(discussion.data.publishedLinks.some(x=>x.problemId==='OP-000001'));
  discussion.openPublishedProblem({currentTarget:{dataset:{uid:'OP-000001'}}});assert.equal(navigation[0],'/pages/published/detail?uid=OP-000001&topicId=5&postNumber=2');
  const item=mount(path.join(mobile,'pages/published/detail'));await item.onLoad({uid:'OP-000001',topicId:'5',postNumber:'2'});item.onShow();assert(item.data.item);assert.equal(item.data.returnFloor.postNumber,2);item.openFloor();assert.equal(navigation[1],'/pages/discussion/detail?topicId=5&postNumber=2');
  item.onHide();assert.equal(item.data.item,null);await item.onShow();assert(item.data.item);
  const logout=await fetch(base+'/api/v1/auth/logout',{method:'POST',headers:{cookie}});
  console.log(JSON.stringify({environment:'Node mocked wx; real v6 HTTPS with pinned certificate',discussion:5,floor:2,published:'OP-000001',linked:true,returnFloor:true,hideClears:true,returnRevalidated:true,logoutStatus:logout.status},null,2));
})().catch(e=>{console.error(e.message);process.exitCode=1});
