async page => {
  const base = 'http://127.0.0.1:18998', results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, colorScheme: 'dark'});
    const p = await context.newPage();
    async function contrast(selector) {
      const result = await p.locator(selector).first().evaluate(el => {
        const parse = value => (value.match(/[\d.]+/g) || []).map(Number);
        const fg = parse(getComputedStyle(el).color);
        let node = el, bg;
        while (node) {
          const candidate = parse(getComputedStyle(node).backgroundColor);
          if (candidate.length >= 3 && (candidate.length < 4 || candidate[3] === 1)) { bg = candidate; break; }
          node = node.parentElement;
        }
        if (!bg || fg.length < 3) return null;
        const luminance = rgb => rgb.slice(0, 3).map(x => x / 255).map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4)
          .reduce((sum, value, i) => sum + value * [.2126, .7152, .0722][i], 0);
        const a = luminance(fg), b = luminance(bg);
        return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
      });
      if (result === null || result < 4.5) throw new Error(`low contrast ${selector}: ${result}`);
    }
    await p.goto(base + '/login?next=/account');
    await p.locator('[name=email]').fill('qiao.bei@outside.example');
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button[type="submit"]').click();
    const select = p.locator('[data-appearance-mode]');
    await p.waitForFunction(() => !document.querySelector('[data-appearance-mode]').disabled);
    if (await p.evaluate(() => document.documentElement.dataset.colorScheme) !== 'dark') throw new Error('system dark');
    await p.emulateMedia({colorScheme: 'light'});
    await p.waitForFunction(() => document.documentElement.dataset.colorScheme === 'light');
    await p.emulateMedia({colorScheme: 'dark'});
    await p.waitForFunction(() => document.documentElement.dataset.colorScheme === 'dark');
    await select.selectOption('light');
    await p.screenshot({path: `docs/worklog/l184/appearance-light-${width}.png`});
    await p.reload();
    if (await p.locator('[data-appearance-mode]').inputValue() !== 'light' ||
        await p.evaluate(() => document.documentElement.dataset.colorScheme) !== 'light') throw new Error('light persistence');
    const other = await context.newPage();
    await other.goto(base + '/account');
    await other.locator('[data-appearance-mode]').selectOption('dark');
    await p.waitForFunction(() => document.documentElement.dataset.colorScheme === 'dark');
    await p.locator('[data-appearance-privacy]').check();
    await p.waitForFunction(() => document.documentElement.dataset.privacy === 'on');
    if (await p.locator('[data-private-identity]').getAttribute('aria-label') !== '我的' ||
        await p.locator('[data-unread-badge]').getAttribute('aria-label') !== '通知' ||
        await p.locator('[data-private-identity]').evaluate(el => getComputedStyle(el).fontSize) !== '0px') throw new Error('privacy display');
    if ((await p.request.get(base + '/api/v1/me')).status() !== 200) throw new Error('privacy altered authentication');
    await other.waitForFunction(() => document.documentElement.dataset.privacy === 'on');
    await contrast('.account-home__intro h1');
    await contrast('.account-home__groups a');
    await contrast('.account-home__footer button');
    await p.keyboard.press('Tab');
    const focus = p.locator(':focus-visible').first();
    if (!await focus.count() || await focus.evaluate(el => getComputedStyle(el).outlineStyle) === 'none') throw new Error('keyboard focus is not visible');
    await p.screenshot({path: `docs/worklog/l184/appearance-account-${width}.png`, fullPage: true});
    for (const [path, selector] of [
      ['/', '.story h2 a'],
      ['/news', '.news-story h3 a'],
      ['/communities', '.board-grid a'],
      ['/discussions?sort=new', '.topic-row .title-link'],
      ['/search?q=' + encodeURIComponent('紧性') + '&scope=discussion', '.search-results a'],
      ['/account/notifications', 'main h1'],
    ]) {
      await p.goto(base + path);
      await p.locator(selector).first().waitFor();
      await contrast(selector);
      if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('page overflow: ' + path);
    }
    await p.goto(base + '/discussions/102?postNumber=3');
    await p.locator('#post-3 .formula-scroll .katex').first().waitFor();
    await contrast('.thread-head .board');
    await contrast('#post-3 .floor-author');
    await contrast('#post-3 .floor-body h2');
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('discussion overflow');
    await p.screenshot({path: `docs/worklog/l184/appearance-discussion-${width}.png`});
    await p.goto(base + '/problems/Q-A');
    await p.locator('.problem-page').waitFor();
    await contrast('.problem-header h1');
    await contrast('.problem-prose');
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('problem overflow');
    await p.screenshot({path: `docs/worklog/l184/appearance-problem-${width}.png`});
    await p.goto(base + '/discussions/102/reply');
    await p.locator('textarea[name=sourceMarkdown]').fill('$$' + '\\frac{1}{x}+'.repeat(24) + '1$$');
    await p.locator('[data-formula-live-output] .katex').first().waitFor();
    await contrast('textarea[name=sourceMarkdown]');
    await contrast('[data-formula-live-output] .formula-scroll');
    await contrast('.editor-math button');
    const sizes = await p.locator('[data-formula-live-output] .formula-scroll').first().evaluate(el => ({scroll: el.scrollWidth, width: el.clientWidth}));
    if (width === 390 && sizes.scroll <= sizes.width) throw new Error('long formula did not stay scrollable');
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('editor overflow');
    await p.screenshot({path: `docs/worklog/l184/appearance-editor-${width}.png`});
    await p.getByRole('button', {name: '整篇预览'}).click();
    await p.locator('[data-preview-output] .formula-scroll .katex').first().waitFor();
    const full = await p.locator('[data-preview-output] .formula-scroll').first().evaluate(el => ({scroll: el.scrollWidth, width: el.clientWidth}));
    if (width === 390 && full.scroll <= full.width) throw new Error('long full preview formula did not stay scrollable');
    if (await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) throw new Error('full preview overflow');
    results.push({width, system: 'follows changes', explicit: 'persists and syncs', privacy: 'header only', discussion: 'ok', problem: 'ok', formula: sizes, fullPreview: full});
    await context.close();
  }
  const blocked = await page.context().browser().newContext();
  await blocked.addInitScript(() => Object.defineProperty(window, 'localStorage', {get() { throw new Error('blocked'); }}));
  const p = await blocked.newPage();
  await p.goto(base + '/login?next=/account');
  await p.locator('[name=email]').fill('qiao.bei@outside.example');
  await p.locator('[name=password]').fill('fixture-password');
  await p.locator('form[action="/login"] button[type="submit"]').click();
  await p.locator('[data-appearance-mode]').selectOption('dark');
  await p.getByRole('status').filter({hasText: '仅在当前页面生效'}).waitFor();
  if (await p.evaluate(() => document.documentElement.dataset.colorScheme) !== 'dark') throw new Error('storage failure fallback');
  await blocked.close();
  results.push({storageBlocked: 'temporary setting and explanation'});
  return results;
}
