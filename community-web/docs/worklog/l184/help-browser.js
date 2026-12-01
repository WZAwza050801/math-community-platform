async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18930';
  const results = [];
  const assert = (value, message) => { if (!value) throw new Error(message); };
  for (const width of [1100, 801, 390]) for (const colorScheme of ['light', 'dark']) {
    const context = await browser.newContext({viewport: {width, height: 844}, colorScheme});
    const p = await context.newPage();
    await p.goto(base + '/');
    if (width <= 800) {
      await p.locator('details.sections-menu > summary').click();
      await p.locator('.sections-mobile a[href="/help"]').click();
    } else {
      const boxes = await p.locator('.mast > .brand, .mast > .sections, .mast > .finder, .mast > .account').evaluateAll(els => els.map(el => {
        const r = el.getBoundingClientRect(); return {left: r.left, right: r.right};
      }));
      assert(boxes.every((box, i) => box.left >= 0 && box.right <= width + 1 && (!i || boxes[i - 1].right <= box.left + 1)), `header overlaps ${width}: ${JSON.stringify(boxes)}`);
      await p.locator('.sections a[href="/help"]').click();
    }
    assert(new URL(p.url()).pathname === '/help', 'help navigation');
    assert(await p.locator('h1').innerText() === '使用帮助', 'help heading');
    assert(await p.locator('.help-content section').count() === 6, 'six sections');
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'help horizontal overflow');
    for (const selector of ['.help-heading p', '.help-nav a', '.help-content p', '.help-content p a', '.help-content code']) {
      const ratio = await p.locator(selector).first().evaluate(el => {
        const rgb = value => (value.match(/[\d.]+/g) || []).map(Number);
        const luminance = values => values.slice(0, 3).map(x => x / 255)
          .map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4)
          .reduce((sum, x, i) => sum + x * [.2126, .7152, .0722][i], 0);
        const foreground = rgb(getComputedStyle(el).color);
        let node = el, background;
        while (node) {
          const value = rgb(getComputedStyle(node).backgroundColor);
          if (value.length >= 3 && (value.length < 4 || value[3] === 1)) { background = value; break; }
          node = node.parentElement;
        }
        if (!background || foreground.length < 3) return 0;
        const a = luminance(foreground), b = luminance(background);
        return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
      });
      assert(ratio >= 4.5, `${selector} contrast ${ratio}`);
    }
    if (width !== 801) await p.screenshot({path: `docs/worklog/l184/help-${browser.browserType().name()}-${colorScheme}-${width}.png`});
    const link = p.locator('.help-nav a[href="#appeal"]');
    await link.focus();
    await p.keyboard.press('Enter');
    assert(new URL(p.url()).hash === '#appeal', 'keyboard anchor');
    assert(await p.locator('#appeal').isVisible(), 'appeal section visible');
    await p.locator('#appeal a').first().click();
    assert(new URL(p.url()).pathname === '/login' && new URL(p.url()).searchParams.get('next') === '/account/reports', 'guest login destination');
    await p.locator('[name=email]').fill('lin.an@campus.example');
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
    assert(new URL(p.url()).pathname === '/account/reports', 'login return');
    await p.goto(base + '/account');
    await p.getByRole('link', {name: '使用帮助'}).click();
    assert(new URL(p.url()).pathname === '/help', 'account help link');
    assert(await p.locator('#appeal a').first().getAttribute('href') === '/account/reports', 'logged in direct destination');
    results.push({width, colorScheme, navigation: 'passed', keyboard: 'passed', loginReturn: 'passed'});
    await context.close();
  }
  const staff = await browser.newContext({viewport: {width: 801, height: 844}});
  const staffPage = await staff.newPage();
  await staffPage.goto(base + '/login');
  await staffPage.locator('[name=email]').fill('s1@campus.example');
  await staffPage.locator('[name=password]').fill('fixture-password');
  await staffPage.locator('form[action="/login"] button').click();
  await staffPage.locator('.mast > .account').waitFor({state: 'visible'});
  const staffBoxes = await staffPage.locator('.mast > .brand, .mast > .sections, .mast > .finder, .mast > .account').evaluateAll(els => els.map(el => {
    const r = el.getBoundingClientRect(); return {left: r.left, right: r.right};
  }));
  assert(staffBoxes.every((box, i) => box.left >= 0 && box.right <= 802 && (!i || staffBoxes[i - 1].right <= box.left + 1)), `staff header overlaps: ${JSON.stringify(staffBoxes)}`);
  await staff.close();
  results.push({staffHeader801: 'passed'});
  const noJs = await browser.newContext({javaScriptEnabled: false, viewport: {width: 390, height: 844}});
  const p = await noJs.newPage();
  await p.goto(base + '/');
  await p.locator('details.sections-menu > summary').click();
  await p.locator('.sections-mobile a[href="/help"]').click();
  await p.locator('.help-nav a[href="#review"]').click();
  assert(new URL(p.url()).hash === '#review' && await p.locator('#review').isVisible(), 'no JS navigation');
  await noJs.close();
  results.push({javascriptDisabled: 'passed'});
  return results;
}
