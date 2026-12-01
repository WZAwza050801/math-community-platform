async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width, height: 844 } });
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18996/discussions/102#post-700');
    assert(await p.locator('section.floor').count() === 998, 'legacy full page');
    assert(await p.locator('#post-700').count() === 1, 'legacy floor exists');
    await p.locator('#post-700').getByRole('link', { name: '这一楼的链接' }).click();
    assert(p.url().endsWith('?postNumber=700#post-700'), 'canonical link');
    assert(await p.locator('section.floor').count() === 20, 'window page');
    const box = await p.locator('#post-700').boundingBox();
    assert(box.y >= 0 && box.y < 844, 'floor visible');
    await p.screenshot({ path: `docs/worklog/l184/floor-links-${width}.png` });
    await p.goto('http://127.0.0.1:18996/login');
    await p.locator('form[action="/login"] [name=email]').fill('lin.an@campus.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
    await p.goto('http://127.0.0.1:18996/account/notifications');
    await p.getByRole('link', { name: '打开第 700 楼' }).click();
    assert(p.url().endsWith('?postNumber=700#post-700') && await p.locator('section.floor').count() === 20, 'notification window');
    results.push({ width, javascript: false, legacyFloors: 998, windowFloors: 20, notification: true });
    await context.close();
  }
  return results;
}
