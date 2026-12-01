async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({
      javaScriptEnabled: width !== 390, viewport: { width, height: 844 }
    });
    const current = await context.newPage();
    await current.goto('http://127.0.0.1:18984/discussions/102#post-1');
    const [response] = await Promise.all([
      current.waitForResponse(item => item.url().includes('/discussions/102?window=1')),
      current.getByRole('link', { name: '分段阅读长帖' }).click()
    ]);
    assert(response.ok() && await current.locator('.floor').count() === 20, 'first window');
    const bytes = Number(response.headers()['content-length']);
    if (width === 390) await current.screenshot({ path: 'docs/worklog/l184/window-nav-390.png' });
    await current.getByRole('link', { name: '下一段', exact: true }).first().click();
    assert(await current.locator('#post-22').count() === 1 && await current.locator('.floor').count() === 20, 'next window');
    await current.getByRole('link', { name: '上一段', exact: true }).first().click();
    assert(await current.locator('#post-1').count() === 1, 'previous window');
    await current.getByRole('link', { name: '最新楼', exact: true }).first().click();
    assert(await current.locator('#post-1000').count() === 1 && current.url().endsWith('#post-1000'), 'latest floor');
    const form = current.locator('.discussion-pager form').first();
    await form.getByLabel('跳到楼层').fill('70');
    await form.getByRole('button', { name: '前往' }).click();
    assert(current.url().includes('postNumber=70') && current.url().endsWith('#target-floor'), 'jump url');
    assert(await current.locator('#post-70').count() === 1 && await current.locator('.floor').count() === 20, 'jump floor');
    const top = await current.locator('#post-70').evaluate(el => el.getBoundingClientRect().top);
    assert(top >= -2 && top < 844, 'jump scroll');
    await current.screenshot({ path: `docs/worklog/l184/window-page-${width}.png` });
    await current.goto('http://127.0.0.1:18984/discussions/102?postNumber=57');
    assert((await current.locator('body').innerText()).includes('第 57 楼已经撤下'), 'withdrawn target');
    const legacyResponse = await current.goto('http://127.0.0.1:18984/discussions/102#post-70');
    assert(await current.locator('.floor').count() === 998 && await current.locator('#post-70').count() === 1, 'legacy hash');
    results.push({ width, javascript: width !== 390, firstWindowBytes: bytes,
      legacyBytes: Number(legacyResponse.headers()['content-length']), targetTop: top, oldFloors: 998 });
    await context.close();
  }
  return results;
}
