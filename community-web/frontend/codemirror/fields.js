import {Compartment, EditorState, Prec} from '@codemirror/state';
import {EditorView, keymap, placeholder} from '@codemirror/view';
import {history, historyKeymap, defaultKeymap} from '@codemirror/commands';
import {markdown} from '@codemirror/lang-markdown';
import {intelligence} from './intelligence.js';

function attach(field) {
  const board=field.dataset.mi==='board';
  const compact=board || field.dataset.mi==='compact';
  const host=document.createElement('div');
  host.className='mi-host';
  host.style.setProperty('--mi-height',board ? '2.2em' : Math.min(19,Math.max(3.5,field.rows*1.6))+'em');
  const label=field.getAttribute('aria-label') || field.labels?.[0]?.firstChild?.textContent.trim() ||
    field.placeholder || '正文';
  const editable=new Compartment();
  const access=()=>[EditorState.readOnly.of(field.disabled || field.readOnly),
    EditorView.editable.of(!field.disabled && !field.readOnly)];
  let importing=false;
  const extensions=[
    history(), intelligence(board?'math':'markdown',compact),
    board ? [] : markdown({addKeymap:false,completeHTMLTags:false}),
    editable.of(access()),EditorView.lineWrapping,placeholder(field.placeholder || ''),
    EditorView.contentAttributes.of({'aria-label':label,'aria-required':String(field.required)}),
    Prec.highest(keymap.of([{key:'Mod-Enter',run:v=>{
      if (!field.form?.matches('[data-chat]') || v.composing) return false;
      field.form.requestSubmit();
      return true;
    }}])),
    keymap.of([...historyKeymap,...defaultKeymap]),
    EditorState.transactionFilter.of(tr=>{
      if (!tr.docChanged || importing) return tr;
      if (field.readOnly || field.disabled || (board && tr.newDoc.lines>1)) return [];
      if (field.maxLength>0 && tr.newDoc.length>field.maxLength) {
        hint.textContent='最多可输入 '+field.maxLength+' 个字符。';
        return [];
      }
      return tr;
    }),
    EditorView.updateListener.of(update=>{
      if (importing || !(update.docChanged || update.selectionSet)) return;
      const {from,to,anchor}=update.state.selection.main;
      if (update.docChanged) {
        hint.textContent='';
        field.value=update.state.doc.toString();
      }
      field.setSelectionRange(from,to,from===anchor?'forward':'backward');
      if (update.docChanged) {
        importing=true;
        try { field.dispatchEvent(new Event('input',{bubbles:true})); }
        finally { importing=false; }
      }
    })
  ];
  const hint=document.createElement('span');
  hint.setAttribute('role','status');
  const state=()=>EditorState.create({doc:field.value,extensions});
  const view=new EditorView({state:state(),parent:host});
  host.append(hint);
  field.after(host);
  const originalTab=field.getAttribute('tabindex');
  field.tabIndex=-1;
  field.classList.add('mi-source');
  const controller=new AbortController();
  const on=(element,name,fn)=>element?.addEventListener(name,fn,{signal:controller.signal});
  function sync(reset=false) {
    if (importing || !host.isConnected) return;
    const text=field.value;
    importing=true;
    try {
      if (reset) {
        view.setState(state());
        hint.textContent='';
      } else if (text!==view.state.doc.toString() || field.selectionStart!==view.state.selection.main.from ||
                 field.selectionEnd!==view.state.selection.main.to) {
        view.dispatch({
          changes:text===view.state.doc.toString() ? [] : {from:0,to:view.state.doc.length,insert:text},
          selection:{anchor:field.selectionStart,head:field.selectionEnd},scrollIntoView:true
        });
      }
    } finally { importing=false; }
  }
  on(field,'input',()=>sync());
  on(field,'focus',()=>queueMicrotask(()=>{sync();view.focus();}));
  on(field,'invalid',e=>{
    e.preventDefault();
    hint.textContent=field.validationMessage;
    view.focus();
  });
  on(field.form,'reset',()=>queueMicrotask(()=>sync(true)));
  // The shared notebook may replace both defaultValue and value after a discard or remote update.
  const observer=new MutationObserver(changes=>{
    if (changes.some(c=>c.type==='childList') && field.value!==view.state.doc.toString()) sync(true);
    if (changes.some(c=>c.type==='attributes')) view.dispatch({effects:editable.reconfigure(access())});
  });
  observer.observe(field,{attributes:true,attributeFilter:['readonly','disabled'],childList:true});
  return ()=>{
    observer.disconnect();
    controller.abort();
    view.destroy();
    host.remove();
    field.classList.remove('mi-source');
    if (originalTab===null) field.removeAttribute('tabindex');
    else field.setAttribute('tabindex',originalTab);
  };
}

export function mountFields() {
  const active=new Map();
  function refresh() {
    for (const [field,dispose] of active) {
      if (!field.isConnected || (field.dataset.mi==='board' && !mathSelected())) {
        dispose();
        active.delete(field);
      }
    }
    for (const field of document.querySelectorAll('[data-mi]')) {
      if (active.has(field) || field.closest('details:not([open])')) continue;
      if (field.dataset.mi==='board' && !mathSelected()) continue;
      if (field.dataset.mi!=='board' && field.closest('form')?.querySelector('[data-editor-codemirror]')) continue;
      const focus=field===document.activeElement;
      const selected=[field.selectionStart,field.selectionEnd];
      try {
        active.set(field,attach(field));
        if (focus) {
          field.setSelectionRange(...selected);
          field.dispatchEvent(new Event('focus'));
        }
      } catch {
        // Keep the original form usable even if the optional editor cannot start.
      }
    }
  }
  const mathSelected=()=>document.querySelector('[data-tool="math"][aria-pressed="true"]');
  document.addEventListener('toggle',refresh,true);
  const work=document.querySelector('[data-work]');
  if (work) {
    work.addEventListener('click',e=>{
      if (e.target.closest('[data-tool]')) refresh();
    });
    const items=work.querySelector('[data-items]');
    if (items) new MutationObserver(refresh).observe(items.parentNode,{childList:true});
  }
  refresh();
}
