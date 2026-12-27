import {regions} from './regions.js';

const keywords = {
  python:'and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None not or pass raise return True try while with yield range print enumerate len zip sum list dict set tuple sorted abs max min',
  cpp:'auto bool break case catch char class const constexpr continue cout cin double else enum false float for if include int long namespace nullptr private public return size_t static std string struct switch template true typedef using vector void while',
  javascript:'async await break case catch class const continue default else export false for from function if import in let map new null of return switch this throw true try typeof undefined var while yield console Math',
};
keywords.typescript = keywords.javascript + ' abstract any as boolean declare enum implements interface never number readonly string type unknown void';

const templates = {
  frac:'{#{分子}}{#{分母}}', sqrt:'{#{x}}', dfrac:'{#{a}}{#{b}}', sum:'_{#{i=1}}^{#{n}} #{x_i}',
  int:'_{#{a}}^{#{b}} #{f(x)}\\,dx', lim:'_{#{x\\to 0}} #{f(x)}',
  text:'{#{文字}}', mathbb:'{#{R}}', vec:'{#{v}}', overline:'{#{x}}', binom:'{#{n}}{#{k}}',
  'begin{aligned}':'\n#{a} &= #{b}\n\\end{aligned}', 'begin{cases}':'\n#{a} & x>0 \\\\\n0 & x\\le 0\n\\end{cases}',
  'begin{pmatrix}':'\n#{a} & b \\\\\nc & d\n\\end{pmatrix}'
};
const commands = ('alpha beta gamma delta epsilon theta lambda mu nu pi rho sigma tau phi omega varphi Delta Gamma Omega infty '+
  'prod iiint iint oint sin cos tan log ln exp min max partial nabla cdot times div pm mp le leq ge geq neq approx equiv sim '+
  'in notin subset subseteq supset cup cap forall exists emptyset to rightarrow Rightarrow Leftrightarrow mapsto '+
  'left right lvert rvert ldots cdots mathrm mathcal mathbf operatorname hat bar tilde underline displaystyle').split(' ');
export const formulas = [...Object.keys(templates), ...commands].map(name => ({
  label:'\\'+name, type:'function', detail:templates[name] ? '公式模板' : 'LaTeX',
  template:templates[name] ? '\\'+name+templates[name] : undefined
}));

export function suggest(text, pos, mode, explicit) {
  const before = text.slice(0,pos);
  const region = regions(before,mode).find(r=>r.to===pos);
  if (region?.missing && region.from===pos && region.at!=null) {
    const open=/^ {0,3}(?:`{3,}|~{3,})[ \t]*([\w+]*)$/.exec(before.slice(region.at));
    if (open) return {from:pos-open[1].length,options:['python','cpp','c','javascript','typescript','latex']
      .map(label=>({label,type:'type',detail:'代码块语言'}))};
  }
  const slash = /\\(?:begin\{[a-zA-Z]*|[a-zA-Z]*)$/.exec(before);
  if (region?.lang === 'literal') return null;
  if (!region || region.lang==='math') {
    if (!slash && !explicit) return null;
    return {from:slash?.index ?? pos, options:formulas};
  }
  const words = keywords[region.lang];
  if (!words) return null;
  const prefix = /[a-zA-Z_]\w*$/.exec(before)?.[0] || '';
  if (!explicit && prefix.length<2) return null;
  const code = before.slice(region.from);
  const line = code.slice(code.lastIndexOf('\n')+1);
  if (region.lang==='python' ? line.includes('#') : line.includes('//')) return null;
  const names=new Set(words.split(' '));
  const options=[...names].map(label=>({label,type:'keyword',detail:region.lang}));
  for (const word of code.slice(-5000).match(/[a-zA-Z_]\w{2,}/g) || []) {
    if (word!==prefix && !names.has(word)) {
      options.push({label:word, type:'variable', detail:'当前代码块'});
      names.add(word);
    }
    if (options.length>=150) break;
  }
  return {from:pos-prefix.length, options};
}
