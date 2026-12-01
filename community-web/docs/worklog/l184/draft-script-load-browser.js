async page => {
  const browser = page.context().browser(), results = [];
  for (const mode of ['no-js', 'script-failed', 'normal']) {
    for (const width of [1100, 390]) {
      const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: mode !== 'no-js'});
      const p = await context.newPage();
      if (mode === 'script-failed') await p.route('**/static/editor-draft.js?*', route => route.abort());
      await p.goto('http://127.0.0.1:18978/login?next=%2Fdiscussions%2F102%2Freply');
      await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
      await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
      await p.waitForURL('**/discussions/102/reply');
      await p.waitForLoadState('load');
      const status = p.locator('[data-draft-status]');
      const initial = await status.textContent();
      if (mode === 'normal' ? !initial.includes('尝试保存') : !initial.includes('尚未启用')) throw new Error('misleading initial state: ' + mode);
      await p.locator('textarea[name=sourceMarkdown]').fill('脚本加载状态检查');
      if (mode === 'normal' && !(await status.textContent()).includes('已保存')) throw new Error('normal autosave not confirmed');
      if (mode !== 'normal' && !(await status.textContent()).includes('尚未启用')) throw new Error('false autosave confirmation');
      results.push({mode, width, accurateStatus: true});
      await context.close();
    }
  }
  return results;
}
