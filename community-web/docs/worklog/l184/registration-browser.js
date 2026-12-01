async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) for (const js of [true, false]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: js, viewport: { width, height: 844 } });
    const p = await context.newPage();
    const handle = `l184-${width}-${js ? 'j' : 'n'}-${Date.now().toString().slice(-8)}`;
    const email = `${handle}@campus.example`;
    await p.goto('http://127.0.0.1:18992/register');
    const form = p.locator('form[action="/register"]');
    await form.locator('[name=email]').fill(email);
    await form.locator('[name=handle]').fill(handle);
    await form.locator('[name=nickname]').fill('验收账号');
    await form.locator('[name=password]').fill('fixture-password');
    await form.locator('[name=password]').press('Enter');
    assert(p.url().endsWith('/demo/mailbox'), 'demo mailbox');
    const entry = p.locator('main p').filter({ hasText: email });
    await entry.getByRole('link', { name: '打开验证链接' }).click();
    assert((await p.locator('main').textContent()).includes('验证完成'), 'verified');
    await p.getByRole('link', { name: '去登录' }).click();
    await p.locator('form[action="/login"] [name=email]').fill(email);
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] [name=password]').press('Enter');
    assert((await p.locator('main').textContent()).includes('验收账号'), 'registered login');
    results.push({ width, javascript: js, registration: true, demoVerification: true, login: true });
    await context.close();
  }
  return results;
}
