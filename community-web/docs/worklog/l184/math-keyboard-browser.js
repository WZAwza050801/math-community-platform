async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, hasTouch: width === 390, isMobile: width === 390});
    const p = await context.newPage();
    const resources = [];
    p.on('request', request => { if (request.url().includes('/vendor/mathlive/')) resources.push(request.url()); });
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('前后');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(1, 1); });
    if (resources.length) throw new Error('math keyboard loaded before requested');
    await p.locator('summary').filter({hasText: '公式'}).click();
    await p.getByRole('button', {name: '数学键盘', exact: true}).click();
    const field = p.locator('math-field');
    await field.waitFor({state: 'visible'});
    await p.waitForFunction(() => window.mathVirtualKeyboard && window.mathVirtualKeyboard.visible);
    const keyCount = await p.locator('[data-keycap-value]').count();
    if (!keyCount) throw new Error('keyboard has no keys');
    const keyValues = await p.locator('[data-keycap-value]').evaluateAll(nodes => nodes.slice(0, 12).map(node => node.getAttribute('data-keycap-value')));
    const xKey = p.locator('[data-keycap-value="x"]').first();
    const hasXKey = await xKey.count() > 0;
    if (hasXKey) {
      await xKey.click();
      if (!String(await field.evaluate(el => el.value)).includes('x')) throw new Error('virtual key input');
    }
    await field.evaluate(el => { el.value = '\\frac{1}{2}'; });
    await p.screenshot({path: `docs/worklog/l184/math-keyboard-${width}.png`});
    await p.getByRole('button', {name: '插入行内公式'}).click();
    if (await input.inputValue() !== '前\\(\\frac{1}{2}\\)后') throw new Error('formula insertion at cursor');
    await p.getByRole('button', {name: '撤销'}).click();
    if (await input.inputValue() !== '前后') throw new Error('math keyboard undo');
    results.push({width, lazy: true, keyboardVisible: true, keyCount, keyValues, virtualKeyTested: hasXKey, insertion: true, undo: true});
    await context.close();
  }
  return results;
}
