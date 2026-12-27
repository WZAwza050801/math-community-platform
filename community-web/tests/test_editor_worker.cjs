// Verify the shipped classic worker without fetching dependencies or running a browser.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const root='site_app/static/vendor/';
const replies=[];
const context=vm.createContext({postMessage:data=>replies.push(data)});
context.self=context;
context.importScripts=name=>{
  assert.equal(name,'../katex/katex.min.js');
  vm.runInContext(fs.readFileSync(root+'katex/katex.min.js','utf8'),context);
};
vm.runInContext(fs.readFileSync(root+'codemirror/analysis-worker.js','utf8'),context);
function check(text,mode='markdown') {
  context.onmessage({data:{id:18,text,mode}});
  const result=replies.pop();
  assert.equal(result.id,18);
  assert.ok(!result.failed);
  assert.ok(result.marks.length);
  return result.diagnostics;
}
assert.equal(check('中文 $\\squrt{x}$')[0].replacement,'\\sqrt');
assert.equal(check('\\frac{a}{b}','math').length,0);
assert.ok(check('x^2^3','math').length);
for(const [lang,text] of [['cpp','int main( {'],['python','def test(:'],['javascript','let x = ;'],['typescript','const n: number = ;']])
  assert.ok(check('```'+lang+'\n'+text+'\n```').length);
console.log('PASS packaged worker + KaTeX, Python, C/C++, JavaScript and TypeScript');
