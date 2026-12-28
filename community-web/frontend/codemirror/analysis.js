import {parser as python} from '@lezer/python';
import {parser as cpp} from '@lezer/cpp';
import {parser as javascript} from '@lezer/javascript';
import {classHighlighter, highlightTree} from '@lezer/highlight';
import {regions} from './regions.js';
import {formulas} from './suggest.js';

const parsers = {python, cpp, javascript, typescript:javascript.configure({dialect:'ts'})};
const names = {python:'Python',cpp:'C/C++',javascript:'JavaScript',typescript:'TypeScript'};
const typos = new Map([['\\squrt','\\sqrt'],['\\frca','\\frac'],['\\fraq','\\frac'],['\\alhpa','\\alpha']]);
function correction(command) {
  if (typos.has(command)) return typos.get(command);
  if (command.length<4 || command.length>19) return;
  const near = formulas.filter(({label}) => {
    if (label.length!==command.length) return false;
    let errors=0;
    for (let i=1;i<label.length;i++) if (label[i]!==command[i]) errors++;
    return errors===1;
  });
  if (near.length===1) return near[0].label;
}

export function analyze(text, mode, katex) {
  const marks=[], diagnostics=[];
  function mark(a,b,cls) {
    if (b>a && marks.length<24000) marks.push([a,b,cls]);
  }
  function problem(from,to,message,replacement,severity='error') {
    if (diagnostics.length>=50 || diagnostics.some(d=>d.from===from)) return;
    diagnostics.push({from,to,message,replacement,severity});
  }
  function math(body,start,inline) {
    const stack=[];
    for (const match of body.matchAll(/%[^\n]*|\\[a-zA-Z]+|\\[^\n]|[{}_^&=+*/-]|\d+(?:\.\d+)?/g)) {
      const part=match[0], at=start+match.index, end=at+part.length;
      const cls=part[0]==='%' ? 'tok-comment' : part[0]==='\\' ? 'mi-command' :
        /\d/.test(part[0]) ? 'tok-number' : /[{}]/.test(part) ? 'mi-brace' : 'tok-operator';
      mark(at,end,cls);
      if (part==='{') stack.push(at);
      if (part==='}' && stack.pop()===undefined) problem(at,end,'多余的右花括号 }');
      const fix=typos.get(part);
      if (fix) problem(at,end,'无法识别 '+part+'，是否要写 '+fix+'？',fix);
    }
    for (const at of stack) problem(at,at+1,'左花括号没有闭合，缺少 }');
    if (stack.length || !body.trim() || diagnostics.length>=50) return;
    if (body.length>10000) {
      problem(start,start+1,'公式过长，请分段检查。',undefined,'warning');
      return;
    }
    try {
      katex.renderToString(body,{displayMode:!inline,throwOnError:true,trust:false,strict:'ignore',
        maxSize:10,maxExpand:500,macros:{}});
    } catch (err) {
      const offset=Math.max(0,Math.min(body.length-1,err.position ?? 0));
      const cmd=/^\\[a-zA-Z]+/.exec(body.slice(offset))?.[0];
      const width=Math.max(1,cmd?.length || err.length || 1);
      const reason=String(err.message).split(/ at position | at end of input|: [^\n]*\u0332/)[0].replace(/^KaTeX parse error: /,'').slice(0,120);
      const unknown=cmd && /Undefined control sequence/.test(err.message);
      const fix=unknown ? correction(cmd) : undefined;
      const detail=unknown ? '当前排版器无法识别 '+cmd+(fix ? '，是否要写 '+fix+'？' : '') :
        /Double superscript/.test(reason) ? '同一项有两个上标，请用花括号分组。' :
        /Double subscript/.test(reason) ? '同一项有两个下标，请用花括号分组。' :
        /Unknown environment/.test(reason) ? '当前排版器不支持这个环境。' : '检查公式语法 · '+reason;
      problem(start+offset,start+Math.min(body.length,offset+width),detail,fix,
        unknown && !fix || /Unknown environment/.test(reason) ? 'warning' : 'error');
    }
  }
  for (const r of regions(text, mode)) {
    if (r.unmatched) problem(r.from,r.to,r.unmatched+' 没有对应的公式开头');
    if (r.missing) problem(r.at,Math.min(text.length,r.at+1),'缺少结束标记 '+r.missing);
    if (r.lang==='literal' || r.to<=r.from) continue;
    const body=text.slice(r.from,r.to);
    if (r.lang==='math') {
      math(body,r.from,r.inline);
      continue;
    }
    const tree=parsers[r.lang].parse(body);
    highlightTree(tree,classHighlighter,(a,b,cls)=>mark(r.from+a,r.from+b,cls));
    tree.iterate({enter(node) {
      if (!node.type.isError || diagnostics.length>=50) return;
      const a=Math.min(body.length-1,node.from);
      const what = node.from===node.to ? '语句不完整，请检查括号、分隔符或缺失的表达式。' : '这里有无法解析的符号，请检查附近的语法。';
      problem(r.from+a,r.from+Math.max(a+1,node.to),names[r.lang]+' · '+what);
    }});
  }
  diagnostics.sort((a,b)=>a.from-b.from);
  return {marks,diagnostics};
}
