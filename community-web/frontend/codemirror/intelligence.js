import {Prec, StateEffect, StateField} from '@codemirror/state';
import {EditorView, Decoration, keymap, lineNumbers, showPanel, ViewPlugin} from '@codemirror/view';
import {syntaxHighlighting, HighlightStyle, bracketMatching} from '@codemirror/language';
import {tags} from '@lezer/highlight';
import {setDiagnostics, forEachDiagnostic, lintGutter, nextDiagnostic, previousDiagnostic} from '@codemirror/lint';
import {autocompletion, snippetCompletion, acceptCompletion, startCompletion} from '@codemirror/autocomplete';
import {suggest} from './suggest.js';
import './intelligence.css';

const paint = StateEffect.define();
const colors = StateField.define({
  create:()=>Decoration.none,
  update(value,tr) {
    const change=tr.effects.find(e=>e.is(paint));
    return change ? change.value : value.map(tr.changes);
  },
  provide:field=>EditorView.decorations.from(field)
});

// One worker per page. Only accept diagnostics for the exact document that produced them.
let worker, sequence=0;
const waiting=new Map();
function analyze(view, mode, report) {
  const id=++sequence;
  waiting.set(id,report);
  try {
    if (!worker) {
      worker=new Worker('/static/vendor/codemirror/analysis-worker.js?v=mi1');
      worker.onmessage=({data})=>{
        const callback=waiting.get(data.id);
        waiting.delete(data.id);
        callback?.(data);
      };
      worker.onerror=()=>{
        worker?.terminate();
        worker=null;
        for (const callback of waiting.values()) callback({failed:true});
        waiting.clear();
      };
    }
    worker.postMessage({id,text:view.state.doc.toString(),mode});
  } catch {
    waiting.delete(id);
    report({failed:true});
  }
  return id;
}

function inspector(mode) {
  return ViewPlugin.fromClass(class {
    constructor(view) {
      this.view=view;
      this.schedule();
    }
    update(update) {
      if (update.docChanged) this.schedule();
    }
    schedule() {
      this.destroy();
      const view=this.view, doc=view.state.doc;
      this.timer=setTimeout(()=>{
        this.job=analyze(view,mode,result=>{
          if (doc!==view.state.doc || !view.dom.isConnected) return;
          view.dom.classList.toggle('mi-offline',!!result.failed);
          const marks=(result.marks || []).map(([a,b,cls])=>Decoration.mark({class:cls}).range(a,b));
          const issues=(result.diagnostics || []).map(d=>({
            ...d,
            actions:d.replacement ? [{name:'改为 '+d.replacement,apply(v,from,to) {
              if (doc!==v.state.doc || v.state.readOnly) return;
              v.dispatch({changes:{from,to,insert:d.replacement},userEvent:'input.complete'});
              v.focus();
            }}] : undefined
          }));
          const lint=setDiagnostics(view.state,issues);
          view.dispatch(lint,{effects:paint.of(Decoration.set(marks,true))});
        });
      },170);
    }
    destroy() {
      clearTimeout(this.timer);
      waiting.delete(this.job);
    }
  });
}

function button(label, fn) {
  const node=document.createElement('button');
  node.type='button';
  node.textContent=label;
  node.addEventListener('click',fn);
  return node;
}

function statusPanel(view) {
  const dom=document.createElement('div');
  dom.className='mi-panel';
  const position=document.createElement('span');
  const list=document.createElement('div');
  list.className='mi-list';
  list.hidden=true;
  const toggle=button('',()=>{
    list.hidden=!list.hidden;
    toggle.setAttribute('aria-expanded',String(!list.hidden));
  });
  toggle.className='mi-issues';
  toggle.setAttribute('aria-live','polite');
  toggle.setAttribute('aria-expanded','false');
  toggle.title='显示问题列表 · F8 跳到下一处';
  const complete=button('补全',()=>{view.focus();startCompletion(view);});
  complete.title='显示建议 · Ctrl+空格';
  const bar=document.createElement('div');
  bar.className='mi-bar';
  bar.append(toggle,position,complete);
  dom.append(bar,list);
  const locate=offset=>{
    const line=view.state.doc.lineAt(offset);
    return '行 '+line.number+'，列 '+(Array.from(line.text.slice(0,offset-line.from)).length+1);
  };
  function refresh() {
    const nodes=[];
    forEachDiagnostic(view.state,(item,from,to)=>{
      const row=button(locate(from)+'　'+item.message,()=>{
        view.dispatch({selection:{anchor:from,head:to},scrollIntoView:true});
        view.focus();
      });
      row.dataset.severity=item.severity;
      const line=document.createElement('div');
      line.className='mi-problem';
      line.append(row);
      const action=item.actions?.[0];
      if (action && !view.state.readOnly) {
        const fix=button(action.name,()=>action.apply(view,from,to));
        fix.className='mi-fix';
        line.append(fix);
      }
      nodes.push(line);
    });
    list.replaceChildren(...nodes);
    toggle.textContent=view.dom.classList.contains('mi-offline') ? '检查暂不可用' :
      nodes.length ? (nodes.length===50?'50+':nodes.length)+' 处问题' : '未发现问题';
    toggle.disabled=!nodes.length;
    if (!nodes.length) {
      list.hidden=true;
      toggle.setAttribute('aria-expanded','false');
    }
    position.textContent=locate(view.state.selection.main.head);
  }
  return {dom,mount:refresh,update(update) {
    if (update.docChanged || update.transactions.some(tr=>tr.effects.some(e=>e.is(paint)))) refresh();
    else if (update.selectionSet) position.textContent=locate(view.state.selection.main.head);
  }};
}

const headings=HighlightStyle.define([
  {tag:tags.heading,class:'mi-heading'}, {tag:tags.strong,fontWeight:'bold'},
  {tag:tags.emphasis,fontStyle:'italic'}, {tag:tags.url,class:'mi-link'}
]);

export function intelligence(mode='markdown',compact=false) {
  return [
    colors,inspector(mode),syntaxHighlighting(headings),bracketMatching(),
    compact ? [] : [lineNumbers(),lintGutter()],
    EditorView.editorAttributes.of({class:'mi-editor'+(compact?' mi-compact':'')}),
    EditorView.contentAttributes.of({autocorrect:'off',autocapitalize:'off',spellcheck:'false'}),
    showPanel.of(statusPanel),
    autocompletion({
      activateOnTypingDelay:115,
      override:[ctx=>{
        if (ctx.view?.composing) return null;
        const value=suggest(ctx.state.doc.toString(),ctx.pos,mode,ctx.explicit);
        if (!value) return null;
        return {from:value.from, options:value.options.map(o=>o.template ? snippetCompletion(o.template,o) : o)};
      }]
    }),
    Prec.high(keymap.of([
      {key:'Tab',run:acceptCompletion},
      {key:'F8',run:nextDiagnostic,shift:previousDiagnostic}
    ]))
  ];
}
