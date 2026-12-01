async page => {
  const browser = page.context().browser(), marker = 'ROLLBACK-PRIVATE-SYNTHETIC', results = [];
  const assert = (v, m) => { if (!v) throw new Error(m); };
  const initial = await page.request.get('http://127.0.0.1:18949/api/v1/discussions/102');
  assert(initial.ok(), 'old synthetic fixture unavailable');
  const oldPosts = (await initial.json()).posts;
  const source = oldPosts.find(item => item.sourceMarkdown.includes(marker));
  assert(source && source.attachments.length === 1, 'restricted synthetic source or attachment missing');
  const quote = oldPosts.find(item => item.quoteRef && item.quoteRef.postNumber === source.postNumber);
  assert(quote, 'synthetic quote missing');
  const fixture = {post: source.postNumber, quote: quote.postNumber, attachment: source.attachments[0].id};
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
    const p = await context.newPage();
    for (const [label, port, expected] of [['new', 18950, false], ['old', 18949, true], ['old-before', 18948, false]]) {
      const base = `http://127.0.0.1:${port}`;
      const response = await p.goto(`${base}/discussions/102?postNumber=${fixture.post}`);
      assert(response.ok(), `${label} page failed`);
      const body = await p.locator('body').innerText();
      assert(body.includes(marker) === expected, `${label} page visibility`);
      if (label !== 'old-before') {
        assert(await p.locator(`#post-${fixture.post}`).count() === 1, `${label} missing target floor`);
        await p.locator(`#post-${fixture.post}`).screenshot({path: `docs/worklog/l184/rollback-readiness-${label}-${browser.browserType().name()}-${width}.png`});
      }
      const api = await p.request.get(`${base}/api/v1/discussions/102?postNumber=${fixture.post}`);
      assert(api.ok() && (await api.text()).includes(marker) === expected, `${label} API visibility`);
      const file = await p.request.get(`${base}/api/v1/attachments/${fixture.attachment}/content`);
      assert(file.status() === (expected ? 200 : 404), `${label} attachment status ${file.status()}`);
      await p.goto(`${base}/discussions/102?postNumber=${fixture.quote}`);
      assert((await p.locator('body').innerText()).includes(marker) === expected, `${label} quote visibility`);
      results.push({width, version: label, apiAndPageLeak: expected, attachmentStatus: file.status()});
    }
    await context.close();
  }
  return results;
}
