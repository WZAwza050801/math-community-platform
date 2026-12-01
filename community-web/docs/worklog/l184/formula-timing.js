async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    const input = p.locator('textarea[name=sourceMarkdown]');
    const times = [];
    for (let i = 0; i < 5; i++) {
      const started = Date.now();
      await input.fill(`样例 ${i}\n\\(\\frac{a+b}{\\sqrt{x^2+1}}\\)\n$$\n\\int_0^1 x^2\\,dx=\\frac{1}{3}\n$$`);
      await p.waitForFunction(() => document.querySelectorAll('[data-formula-live-output] .katex').length === 2);
      times.push(Date.now() - started);
    }
    results.push({width, inputToRenderedMs: times, includesDebounceMs: 450});
    await context.close();
  }
  return {browser: await page.context().browser().version(), fixture: 'inline fraction and root; block integral', results};
}
