// All positions are UTF-16 offsets, shared by CodeMirror, Lezer and KaTeX.
export const languages = {
  python:'python', py:'python', cpp:'cpp', 'c++':'cpp', c:'cpp', h:'cpp', cc:'cpp',
  js:'javascript', javascript:'javascript', ts:'typescript', typescript:'typescript',
  latex:'math', tex:'math', math:'math'
};

function closing(text, token, start, stop) {
  for (let i=start; i<stop; i++) {
    if (text.startsWith(token, i)) return i;
    if (text[i] === '\\') i++;
  }
  return -1;
}

export function regions(text, mode) {
  const result = [], size = text.length;
  if (mode === 'math') return [{lang:'math', from:0, to:size}];
  const fence = /^ {0,3}(`{3,}|~{3,})[ \t]*([^\s`~]*)[^\n]*/my;
  const env = /\\begin\{([a-zA-Z]+\*?)\}/y;
  for (let i=0; i<size;) {
    const start = i === 0 || text[i-1] === '\n';
    if (start) {
      fence.lastIndex = i;
      const open = fence.exec(text);
      if (open) {
        const key = open[2].toLowerCase();
        const lang = Object.hasOwn(languages, key) ? languages[key] : 'literal';
        const from = Math.min(size, fence.lastIndex+1);
        const end = new RegExp('^ {0,3}'+open[1][0]+'{'+open[1].length+',}[ \\t]*$', 'gm');
        end.lastIndex = from;
        const close = end.exec(text);
        const to = close ? Math.max(from,close.index-1) : size;
        result.push({lang, from, to, at:i, missing: close ? null : open[1]});
        i = close ? end.lastIndex : size;
        continue;
      }
      if (text.startsWith('    ',i) || text[i] === '\t') {
        const end = text.indexOf('\n',i);
        i = end<0 ? size : end+1;
        continue;
      }
    }
    if (text[i] === '`') {
      let head=i+1;
      while (text[head] === '`') head++;
      const tick = text.slice(i,head);
      const tail = text.indexOf(tick, head);
      const lineEnd = text.indexOf('\n',head);
      i = tail<0 ? (lineEnd<0 ? size : lineEnd) : tail+tick.length;
      result.push({lang:'literal', from:head, to:tail<0 ? i : tail});
      continue;
    }
    if (text[i] !== '$' && text[i] !== '\\') { i++; continue; }
    env.lastIndex = i;
    const begin = env.exec(text);
    if (begin) {
      const end = '\\end{'+begin[1]+'}';
      const stop = text.indexOf(end,env.lastIndex);
      const to = stop<0 ? size : stop+end.length;
      result.push({lang:'math',from:i,to,at:i,missing:stop<0 ? end : null});
      i=to;
      continue;
    }
    const left = text.slice(i,i+2);
    const right = left === '\\(' ? '\\)' : left === '\\[' ? '\\]' :
      left === '$$' ? '$$' : text[i] === '$' ? '$' : '';
    if (left==='\\)' || left==='\\]') {
      result.push({lang:'literal',from:i,to:i+2,unmatched:left});
      i+=2;
      continue;
    }
    if (!right) {
      if (start && /^\\[a-zA-Z]+[{\[ _^]/.test(text.slice(i,i+65))) {
        const end = text.indexOf('\n',i);
        const to = end<0 ? size : end;
        result.push({lang:'math',from:i,to});
        i=to;
      } else i+=2;
      continue;
    }
    const from = i + right.length;
    const lineEnd = right === '$' ? text.indexOf('\n',from) : -1;
    const limit = lineEnd<0 ? size : lineEnd;
    const stop = closing(text,right,from,limit);
    const to = stop<0 ? limit : stop;
    // Avoid treating a lone price as unfinished math.
    if (!(right === '$' && stop<0 && /^\d+(?:\.\d+)?(?:\s|$)/.test(text.slice(from,limit)))) {
      result.push({lang:'math',from,to,at:i,missing:stop<0 ? right : null,inline:right === '$' || left === '\\('});
    }
    i = stop<0 ? limit : stop+right.length;
  }
  return result;
}
