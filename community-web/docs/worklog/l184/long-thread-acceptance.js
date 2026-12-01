async page => {
  const check = (value, message) => { if (!value) throw new Error(message); };
  const browser = page.context().browser(), results = [];
  for (const [floors, port] of [[100, 18985], [1000, 18984]]) {
    for (const width of [1100, 390]) {
      const context = await browser.newContext({viewport: {width, height: 844}, javaScriptEnabled: false});
      const current = await context.newPage();
      for (const [mode, suffix, expected] of [
        ['window', '?postNumber=70#post-70', 20],
        ['legacy', '#post-70', floors - 2]
      ]) {
        const timings = [];
        for (let repeat = 0; repeat < 5; repeat++) {
          await current.goto('about:blank');
          const response = await current.goto(`http://127.0.0.1:${port}/discussions/102${suffix}`, {waitUntil: 'load'});
          check(response.ok(), `${floors}/${width}/${mode} HTTP`);
          const info = await current.evaluate(() => {
            const nav = performance.getEntriesByType('navigation')[0];
            return {count: document.querySelectorAll('.floor').length,
              bytes: nav.encodedBodySize, loadMs: nav.loadEventEnd,
              top: document.querySelector('#post-70')?.getBoundingClientRect().top,
              exposed: /撤回的合成正文不可公开|合成待审正文不可公开|合成的受限正文/.test(document.body.innerText)};
          });
          check(info.count === expected && !info.exposed && info.top >= -2 && info.top < 844,
            `${floors}/${width}/${mode}: ${JSON.stringify(info)}`);
          timings.push(info);
        }
        results.push({floors, width, mode, timings});
      }
      await current.goto(`http://127.0.0.1:${port}/discussions/102?postNumber=70#post-70`);
      await current.locator('#post-70 a[href*="/problems/Q-A?topicId=102"]').click();
      check(current.url().includes('postNumber=70'), 'problem lost origin');
      await current.locator('a[href*="/sources/source-02?fromProblem=Q-A"]').first().click();
      check(current.url().includes('postNumber=70'), 'source lost origin');
      await current.locator('a[href="/problems/Q-A?topicId=102&postNumber=70"]').click();
      await current.locator('a[href="/discussions/102?postNumber=70#post-70"]').click();
      check(await current.locator('#post-70').count() === 1 && await current.locator('.floor').count() === 20, 'problem return');
      await current.goto(`http://127.0.0.1:${port}/discussions/102?postNumber=57`);
      check((await current.locator('body').innerText()).includes('第 57 楼已经撤下'), 'withdrawn');
      const old = await current.request.get(`http://127.0.0.1:${port}/api/v1/discussions/102?postNumber=57`);
      const payload = await old.json();
      check(payload.targetState === 'withdrawn' && payload.posts.length === floors - 2, 'legacy API');
      check(!JSON.stringify(payload).includes('合成的受限正文'), 'legacy API restricted');
      await current.screenshot({path: `docs/worklog/l184/long-thread-${browser.browserType().name()}-${floors}-${width}.png`});
      await context.close();
    }
  }
  return {javascript: false, cache: 'same context warm after first navigation', results};
}
