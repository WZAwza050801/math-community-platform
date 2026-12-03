'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const root = path.resolve(__dirname, '../../..');
const mini = path.join(root, 'community-mobile/miniprogram');
const verification = process.argv.includes('--verify');
const output = path.join(__dirname, verification ? 'editor-hs-mini-verified.json' : 'editor-hs-mini-result.json');
const existing = ['published_catalog', 'content_links', 'discussion_attachments', 'formula_render', 'read_lifecycle', 'discussion_problem_navigation', 'problem_math', 'discussion_likes', 'share_routes'];
const run = spawnSync(process.execPath, ['--test', ...existing.map(name => path.join(mini, 'test', name + '.test.js'))], {encoding:'utf8', timeout:30000});
const lines = (run.stdout || '').split(/\r?\n/);
const result = {date:'2026-12-01', node:process.version, mode:'synthetic wx callbacks; no network, server, App or WeChat IDE', existing:{files:existing, exitCode:run.status, totals:lines.filter(line=>/^# (tests|pass|fail|skipped) /.test(line))}, probes:[]};
function mount(relative) {
  let definition;
  let session = {token:'synthetic-token-a', server:'https://synthetic.invalid', generation:1, user:{forumUserId:'synthetic-a', handle:'synthetic-a'}};
  const requests=[], copies=[], navigation=[];
  global.Page = value => {definition=value;};
  global.getApp = () => ({globalData:{apiBase:'https://synthetic.invalid',useFixture:false}});
  global.getCurrentPages = () => [{},{}];
  global.wx = {getStorageSync:()=>JSON.stringify(session),setStorageSync(){}, request:options=>requests.push(options),setClipboardData:options=>copies.push(options.data), navigateTo:options=>navigation.push(options.url), pageScrollTo(){},switchTab(){}};
  const filename = path.join(mini, relative);
  delete require.cache[require.resolve(filename)];require(filename);
  const page = Object.assign({}, definition, {data:{...definition.data},setData(value,done){Object.assign(this.data,value);if(done)done();}});
  return {page,requests,copies,navigation,changeAccount(){session={token:'synthetic-token-b',server:'https://synthetic.invalid',generation:2,user:{forumUserId:'synthetic-b',handle:'synthetic-b'}};}};
}
function respond(env, part, status, data) {
  const request=env.requests.find(value=>!value.done && value.url.includes(part));
  assert(request, 'Missing synthetic request '+part);request.done=true;request.success({statusCode:status,data});
}
const discussion={topic:{id:5,title:'HS synthetic discussion'},targetState:'visible',targetPostNumber:2,posts:[{postId:2,topicId:5,postNumber:2,sourceMarkdown:'HS synthetic account-A text \\(x+1\\)\n\n$$x^2+1$$',attachments:[{id:'hs-pdf',name:'Synthetic attachment.pdf',mediaType:'application/pdf',size:100,contentPath:'/api/v1/attachments/hs-pdf/content'}],author:{handle:'someone',nickname:'Synthetic author'}}],problemUids:[]};
function retained(page) {
  const posts=page.data.posts || [];
  return {posts:posts.length,renderedBlocks:posts.flatMap(post=>post.contentBlocks || []).filter(block=>block.nodes).length,attachments:posts.flatMap(post=>post.attachments || []).length};
}
async function openDiscussion() {
  const env=mount('pages/discussion/detail.js');
  const load=env.page.onLoad({topicId:'5',postNumber:'2'});env.page.onShow();
  respond(env,'/api/v1/discussions/5?postNumber=2',200,discussion);await load;
  assert(retained(env.page).renderedBlocks>0,'synthetic formula must actually generate nodes');
  assert.equal(retained(env.page).attachments,1);
  return env;
}
async function tick(){await new Promise(resolve=>setImmediate(resolve));}
async function main() {
  assert.equal(run.status,0,run.stderr || run.stdout);
  {
    const env=await openDiscussion();
    respond(env,'published-problems?page=0',200,{items:[],nextPage:null});await tick();
    env.changeAccount();env.page.copyFloorSource({currentTarget:{dataset:{number:2}}});
    result.probes.push({name:'copy discussion after account changes',expected:'no clipboard write; clear stale body/formula/attachments',actual:{clipboardWrites:env.copies.length,retained:retained(env.page)},defect:env.copies.length>0 || retained(env.page).posts>0});
  }
  for (const status of [401,403]) {
    const env=await openDiscussion();
    respond(env,'published-problems?page=0',status,{error:{code:'unauthorized',message:'Synthetic session expired'}});await tick();
    env.page.copyFloorSource({currentTarget:{dataset:{number:2}}});
    result.probes.push({name:`association request returns ${status} after body loaded`,expected:'clear old body/formula/attachments/association; refuse copying',actual:{targetState:env.page.data.targetState,retained:retained(env.page),clipboardWrites:env.copies.length,publishedStatus:env.page.data.publishedStatus},defect:env.copies.length>0 || retained(env.page).posts>0});
  }
  {
    const env=await openDiscussion();
    respond(env,'published-problems?page=0',200,{items:[{problemId:'OP-HS',title:'Synthetic approved problem'}],nextPage:null});await tick();
    env.page.onHide();
    result.probes.push({name:'discussion hidden clears loaded body',expected:'old body/formula/attachments absent while hidden',actual:{retained:retained(env.page),associationsRemaining:env.page.data.publishedLinks.length},defect:env.page.data.posts.length>0});
    env.changeAccount();
    const reload=env.page.onShow();
    const loading=retained(env.page);
    respond(env,'/api/v1/discussions/5?postNumber=2',401,{error:{code:'unauthorized',message:'Synthetic session expired'}});await reload;
    result.probes.push({name:'return after account changes rechecks and rejects 401',expected:'no old body while loading or after failed revalidation',actual:{loading,after:retained(env.page),message:env.page.data.message},defect:loading.posts>0 || retained(env.page).posts>0});
  }
  {
    const env=await openDiscussion();
    env.page.onHide();
    const reload=env.page.onShow();const loading=retained(env.page);
    respond(env,'/api/v1/discussions/5?postNumber=2',200,discussion);await reload;
    result.probes.push({name:'normal return reloads formula and attachments',expected:'fresh nodes and attachment restored only after fresh success',actual:{loading,after:retained(env.page)},defect:loading.posts>0 || retained(env.page).posts!==1 || retained(env.page).renderedBlocks===0 || retained(env.page).attachments!==1});
    respond(env,'published-problems?page=0',200,{items:[{problemId:'OP-OLD',title:'stale response'}],nextPage:null});await tick();
    result.probes.push({name:'old association response cannot refill after return',expected:'no old association',actual:{associations:env.page.data.publishedLinks},defect:env.page.data.publishedLinks.some(item=>item.problemId==='OP-OLD')});
  }
  {
    const env=await openDiscussion();
    const pending=env.page.openAttachment({currentTarget:{dataset:{number:2,id:'hs-pdf'}}});
    respond(env,'/api/v1/discussions/5?postNumber=2',401,{error:{code:'unauthorized',message:'Synthetic revoked attachment access'}});await pending;
    result.probes.push({name:'attachment recheck 401 clears cached body/formula/attachments',expected:'no retained content or busy attachment',actual:{retained:retained(env.page),attachmentBusy:env.page.data.attachmentBusy},defect:retained(env.page).posts>0 || env.page.data.attachmentBusy});
  }
  {
    const env=await openDiscussion();
    respond(env,'/api/v1/me/discussions/5/likes',401,{error:{code:'unauthorized',message:'Synthetic session expired'}});await tick();
    result.probes.push({name:'private likes read 401 clears old floor',expected:'no old body/formula/attachments or like state',actual:{retained:retained(env.page),likeStatus:env.page.data.likeStatus},defect:retained(env.page).posts>0});
  }
  {
    const env=await openDiscussion();const removed=[];
    global.wx.downloadFile=options=>options.success({statusCode:403,tempFilePath:'wxfile://hs-denied'});
    global.wx.getFileSystemManager=()=>({unlink:options=>removed.push(options.filePath)});
    const pending=env.page.openAttachment({currentTarget:{dataset:{number:2,id:'hs-pdf'}}});
    respond(env,'/api/v1/discussions/5?postNumber=2',200,discussion);await pending;
    result.probes.push({name:'attachment download 403 clears floor and discards temporary file',expected:'no content or attachment file retained',actual:{retained:retained(env.page),removed},defect:retained(env.page).posts>0 || removed.length!==1});
  }
  const detail={problem_id:'OP-HS',reviewed_version:1,identity:{title:'Synthetic approved problem'},statements:{original:{text:'Original',latex:''},normalized:{text:'Synthetic statement',latex:'x+1'},reader_summary:{one_sentence:''}},provenance:{source_urls:[],original_work:'',exact_citation:''},open_status:{status:'status_uncertain',confidence_level:'limited',last_checked_at:'',human_verified:false,evidence:[]},discussions:[{topicId:5,title:'Synthetic discussion'}],projectionHash:'a'.repeat(64)};
  {
    const env=mount('pages/published/detail.js');const load=env.page.onLoad({uid:'OP-HS',topicId:'5',postNumber:'2'});env.page.onShow();
    respond(env,'published-problems/OP-HS',200,detail);await load;
    env.changeAccount();env.page.copyStatement();
    result.probes.push({name:'approved page action after account change',expected:'copy blocked and old snapshot cleared',actual:{clipboardWrites:env.copies.length,snapshotRemaining:Boolean(env.page.data.item)},defect:Boolean(env.page.data.item)});
  }
  result.layout={inspectionOnly:true,viewports:[390,320],discussionBodyEstimatedWidthPx:{390:241.28,320:197.97},localOverflowGuards:['.body min-width:0','.post-text overflow-wrap:anywhere','.content-link overflow-wrap:anywhere','.formula/.code-block overflow-x:auto'],unverified:['actual WXML/WXSS rendering and touch/scroll','long title/summary/provenance/LaTeX source wrapping on approved page','native clipboard and attachment viewer, Bilibili handoff']};
  result.externalConditions=['Use an independently reserved WeChat IDE project or copy after saving current work; no active v6/v7 mutation','Formal AppID and reachable HTTPS request/download domains for real-device checks','390/320 px visual check: long title/provenance/URL/LaTeX, local matrix scroll, invalid formula source, empty/error/retry','Actual clipboard permission/failure, PNG/PDF/DOCX native preview and Bilibili copied URL/P-number handoff','Real account expiry and source switch: old body/association/likes absent and delayed replies ignored'];
  result.verification={requested:verification,passed:run.status===0 && result.probes.every(probe=>!probe.defect),observedDefects:result.probes.filter(probe=>probe.defect).length};
  fs.writeFileSync(output,JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify({existing:result.existing,probes:result.probes,output},null,2));
  if (verification) assert.equal(result.probes.filter(probe=>probe.defect).length,0,'Synthetic regression probes still reproduce stale-content defects');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
