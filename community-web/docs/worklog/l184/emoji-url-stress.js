async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto('http://127.0.0.1:18959/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    const source = p.locator('textarea[name=sourceMarkdown]');
    for (const suffix of ['', ' ']) {
      const input = 'https://a'.repeat(5000) + suffix;
      await source.fill(input);
      await source.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
      await p.locator('[data-emoji-menu] summary').click();
      const button = p.locator('[data-emoji-grid] button').first();
      await button.waitFor();
      await p.evaluate(() => {
        let start;
        document.querySelector('[data-emoji-grid] button').addEventListener('click', () => {start = performance.now();}, {once: true, capture: true});
        document.querySelector('textarea[name=sourceMarkdown]').addEventListener('input', () => {
          queueMicrotask(() => {window.__emojiInsertMs = performance.now() - start;});
        }, {once: true, capture: true});
      });
      await button.click();
      const actual = await source.inputValue();
      const expected = input + (suffix ? '' : ' ') + ':emoji[compass-cat-wave]:';
      if (actual !== expected) throw new Error('long source altered');
      results.push({width, characters: input.length, suffixSpace: !!suffix, eventMs: await p.evaluate(() => window.__emojiInsertMs)});
    }
    await context.close();
  }
  return results;
}
