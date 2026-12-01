async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) for (const js of [true, false]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: js, viewport: { width, height: 844 } });
    const p = await context.newPage();
    const target = '/discussions/102?postNumber=70#post-70';
    await p.goto('http://127.0.0.1:18991/login?' + new URLSearchParams({ next: target }));
    const form = p.locator('form[action="/login"]');
    await form.locator('[name=email]').fill('lin.an@campus.example');
    await form.locator('[name=password]').fill('wrong-password');
    if (js) {
      await context.setOffline(true);
      await form.locator('[name=password]').press('Enter');
      assert((await form.locator('[data-auth-status]').textContent()).includes('网络未连接'), 'offline feedback');
      assert(await form.getByRole('button', { name: '登录' }).isEnabled(), 'offline retry');
      await context.setOffline(false);
    }
    await form.locator('[name=password]').press('Enter');
    assert((await p.getByRole('alert').textContent()).includes('邮箱或密码不正确'), 'error feedback');
    assert(await form.locator('[name=email]').inputValue() === 'lin.an@campus.example', 'email retained');
    assert(await form.locator('[name=password]').inputValue() === '', 'password cleared');
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    await p.screenshot({ path: `docs/worklog/l184/auth-${width}-${js ? 'js' : 'nojs'}.png` });
    await form.locator('[name=password]').fill('fixture-password');
    if (js) {
      await p.route('**/login', async route => { await new Promise(resolve => setTimeout(resolve, 500)); await route.continue(); }, { times: 1 });
      const pending = await form.evaluate(node => {
        node.requestSubmit();
        return { disabled: node.querySelector('button[type=submit]').disabled, status: node.querySelector('[data-auth-status]').textContent };
      });
      assert(pending.disabled && pending.status.includes('正在登录'), 'duplicate submit blocked');
      await p.waitForURL('**/discussions/102?postNumber=70#post-70');
    } else {
      await form.locator('[name=password]').press('Enter');
    }
    assert(p.url().endsWith(target), 'return to floor with fragment');
    assert(await p.locator('#post-70').count() === 1, 'floor visible');
    await p.goto('http://127.0.0.1:18991/login');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] [name=password]').press('Enter');
    assert(p.url().endsWith('/account') && (await p.locator('main').textContent()).includes('乔北'), 'switch account');
    await p.goto('http://127.0.0.1:18991/register');
    assert((await p.locator('main').textContent()).includes('暂时不能在网页注册'), 'unavailable registration is clear');
    assert(await p.locator('form[action="/register"]').count() === 0, 'no broken registration');
    results.push({ width, javascript: js, error: true, next: true, switchAccount: true });
    await context.close();
  }
  return results;
}
