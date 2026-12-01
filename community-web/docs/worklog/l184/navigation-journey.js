async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18990/');
    if (width < 600) {
      const summary = p.locator('[data-sections-menu] summary');
      await summary.focus();
      await p.keyboard.press('Enter');
      assert(await p.locator('[data-sections-menu]').evaluate(node => node.open), 'keyboard menu');
      await p.locator('.sections-mobile').getByRole('link', { name: '专题' }).click();
    } else {
      await p.locator('.sections').getByRole('link', { name: '专题' }).click();
    }
    assert(await p.locator('nav a[aria-current=page]').filter({ hasText: '专题' }).count() === 2, 'current community');
    const directory = p.locator('.community-search');
    await directory.locator('input').fill('数论');
    await directory.getByRole('button', { name: '查找' }).click();
    await p.locator('[data-community=number-theory] a').click();
    assert(p.url().endsWith('/communities/number-theory'), 'community URL');
    await p.locator('.topic-row .title-link').first().click();
    assert(p.url().includes('/discussions/') && p.url().includes('window=1'), 'window discussion');
    await p.goBack();
    assert(p.url().includes('/communities/number-theory'), 'return community');
    if (width < 600) {
      await p.locator('[data-sections-menu] summary').click();
      await p.locator('.sections-mobile').getByRole('link', { name: '最新讨论' }).click();
    } else {
      await p.locator('.sections').getByRole('link', { name: '最新讨论' }).click();
    }
    assert(await p.locator('nav a[aria-current=page]').filter({ hasText: '最新讨论' }).count() === 2, 'current discussions');
    const finder = p.locator('.finder');
    await finder.locator('[name=scope]').selectOption('discussion');
    await finder.locator('[name=q]').fill('合成');
    await finder.getByRole('button', { name: '搜索' }).click();
    assert(p.url().includes('/search?') && p.url().includes('scope=discussion'), 'search URL');
    const text = await p.locator('.search-results a').first().textContent();
    await p.locator('.search-results a').first().click();
    assert(p.url().includes('/discussions/'), 'search to discussion');
    await p.goBack();
    assert((await p.locator('.search-results a').first().textContent()) === text, 'return to search');
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    await p.screenshot({ path: `docs/worklog/l184/navigation-journey-${width}.png` });
    results.push({ width, directory: true, community: true, discussion: true, search: true, back: true });
    await context.close();
  }
  return results;
}
