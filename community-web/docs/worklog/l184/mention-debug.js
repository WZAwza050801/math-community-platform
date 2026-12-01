async page => {
  const context = await page.context().browser().newContext({viewport:{width:1100,height:844}});
  const p = await context.newPage(), errors = [], requests = [];
  p.on('pageerror', e => errors.push(e.message));
  p.on('request', r => {if (r.url().includes('user-suggestions')) requests.push(r.url());});
  await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
  const login=p.locator('form[action="/login"]');
  await login.locator('[name=email]').fill('qiao.bei@outside.example');
  await login.locator('[name=password]').fill('fixture-password');
  await login.getByRole('button',{name:'登录'}).click();
  const input=p.locator('textarea[name=sourceMarkdown]');
  await input.evaluate(el => { window.debugMentionEvents = []; for (const type of ['input','compositionstart','compositionend','focus','blur']) el.addEventListener(type, e => window.debugMentionEvents.push({type, isComposing:e.isComposing, value:el.value, start:el.selectionStart})); });
  await input.fill('你好 @林');
  await p.waitForTimeout(1200);
  const state=await input.evaluate(el=>({value:el.value,start:el.selectionStart,end:el.selectionEnd,focused:document.activeElement===el,expanded:el.getAttribute('aria-expanded')}));
  const events=await p.evaluate(()=>window.debugMentionEvents);
  const status=await p.locator('[data-mention-status]').textContent();
  const option=await p.getByRole('option').allTextContents();
  await context.close();
  return {errors,requests,state,status,option,events};
}
