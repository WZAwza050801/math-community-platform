async page => {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const outcomes = [];
  for (const [width, port] of [[1100, 18985], [1100, 18984], [390, 18984]]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto('about:blank');
    const response = await page.goto(`http://127.0.0.1:${port}/discussions/102?baseline=${width}#post-70`, { waitUntil: 'load' });
    await page.waitForTimeout(250);
    const data = await page.evaluate(() => {
      const floor = document.querySelector('#post-70');
      const nav = performance.getEntriesByType('navigation')[0];
      return { floors: document.querySelectorAll('.floor').length, top: floor?.getBoundingClientRect().top,
        title: document.title, htmlBytes: nav?.encodedBodySize, loadMs: nav?.loadEventEnd,
        problemLink: Boolean(document.querySelector('a[href*="/problems/Q-A"]')),
        leaked: /撤回的合成正文不可公开|合成待审正文不可公开|合成的受限正文/.test(document.body.innerText) };
    });
    assert(response.status() === 200 && data.top >= -2 && data.top < 844, 'old hash did not reach floor 70: ' + JSON.stringify({ status: response.status(), ...data }));
    assert(!data.leaked && data.problemLink, 'visibility or problem link failed');
    if (width === 390) await page.screenshot({ path: 'docs/worklog/l184/baseline-1000-mobile.png' });
    if (width === 1100 && port === 18984) await page.screenshot({ path: 'docs/worklog/l184/baseline-1000-desktop.png' });
    outcomes.push({ width, port, ...data });
  }
  const api = await page.request.get('http://127.0.0.1:18984/api/v1/discussions/102?postNumber=57');
  const payload = await api.json();
  assert(payload.targetState === 'withdrawn' && payload.posts.length === 998, 'old API contract');
  assert(payload.posts.every(post => post.postNumber !== 57 && post.postNumber !== 1001), 'private floor exposed');
  const context = await page.context().browser().newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 } });
  const noJs = await context.newPage();
  await noJs.goto('http://127.0.0.1:18984/discussions/102#post-70');
  const noJsTop = await noJs.locator('#post-70').evaluate(el => el.getBoundingClientRect().top);
  assert(noJsTop >= -2 && noJsTop < 844, 'no-JS old hash failed');
  await context.close();
  return { outcomes, oldApiFloors: payload.posts.length, withdrawnState: payload.targetState, noJsTop };
}
