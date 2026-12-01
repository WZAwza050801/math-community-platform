async page => {
  const base = 'http://127.0.0.1:18956', browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    const events = [];
    p.on('request', request => {
      try {
        const url = new URL(request.url());
        if (url.hostname === 'api.bilibili.com' && url.searchParams.has('cid'))
          events.push({type: 'api', path: url.pathname, cid: url.searchParams.get('cid')});
      } catch (_) {}
    });
    p.on('response', response => {
      if (response.url().startsWith('https://player.bilibili.com/player.html'))
        events.push({type: 'response', status: response.status()});
    });
    p.on('requestfailed', request => {
      if (request.url().startsWith('https://player.bilibili.com/player.html'))
        events.push({type: 'failed', error: request.failure()?.errorText});
    });
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    await p.locator('textarea[name=sourceMarkdown]').fill('公开课程：\n\n[bili]BV1eY4y1W7Gd?p=2[/bili]\n\n[bili]av640417617[/bili]');
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.waitFor({state: 'visible'});
    if (await preview.locator('[data-bili-player]').count() !== 2) throw new Error('preview players missing');
    const previewSources = await preview.locator('[data-bili-player]').evaluateAll(nodes => nodes.map(n => n.dataset.biliPlayer));
    if (!previewSources[0].includes('page=2') || !previewSources[1].includes('page=1')) throw new Error('preview part mismatch');
    const previewStart = events.length;
    await preview.locator('[data-bili-player]').first().click();
    const previewFrame = await (await preview.locator('iframe.editor-bili-frame').elementHandle()).contentFrame();
    let previewProgressed = false;
    try { await previewFrame.waitForFunction(() => document.querySelector('video')?.currentTime > 1, null, {timeout: 15000}); previewProgressed = true; } catch (_) {}
    const previewCid = events.slice(previewStart).find(item => item.path === '/x/player/wbi/playurl')?.cid ?? null;
    if (previewProgressed && previewCid !== '33401604952') throw new Error('preview played the wrong part');
    await p.getByRole('button', {name: '返回编辑'}).click();
    const intent = await p.locator('input[name=intentId]').inputValue();
    await p.getByRole('button', {name: '发表回复'}).click();
    const receipt = await (await context.request.get(base + '/api/v1/me/submissions/reply/' + encodeURIComponent(intent))).json();
    if (!receipt.found || receipt.state !== 'published') throw new Error('not published');
    await p.goto(base + `/discussions/102?postNumber=${receipt.postNumber}#post-${receipt.postNumber}`);
    const floor = p.locator('#post-' + receipt.postNumber), observations = [];
    if (await floor.locator('iframe').count()) throw new Error('unexpected eager player');
    for (const [index, expected] of [[0, 2], [1, 1]]) {
      const eventStart = events.length;
      const button = floor.locator('[data-bili-player]').first();
      await button.click();
      const frameElement = floor.locator('iframe.editor-bili-frame').nth(index);
      await frameElement.waitFor({state: 'visible'});
      const src = new URL(await frameElement.getAttribute('src'));
      if (src.searchParams.get('page') !== String(expected)) throw new Error('published part mismatch');
      const expectedHref = index === 0 ? 'https://www.bilibili.com/video/BV1eY4y1W7Gd?p=2' : 'https://www.bilibili.com/video/av640417617?p=1';
      if (!await floor.locator(`a[href="${expectedHref}"]`).count()) throw new Error('fallback link missing');
      const frame = await (await frameElement.elementHandle()).contentFrame();
      let content = null, video = null, progressed = false;
      try {
        await frame.waitForLoadState('domcontentloaded', {timeout: 15000});
        await frame.waitForTimeout(2500);
        content = (await frame.locator('body').innerText({timeout: 5000})).slice(0, 300);
        const videoElement = frame.locator('video').first();
        if (await videoElement.count()) {
          try { await frame.waitForFunction(() => document.querySelector('video')?.currentTime > 1, null, {timeout: 10000}); progressed = true; } catch (_) {}
          video = await videoElement.evaluate(v => ({currentTime: v.currentTime, paused: v.paused, readyState: v.readyState, error: v.error?.code ?? null, width: v.videoWidth, height: v.videoHeight}));
        }
      } catch (error) { content = 'frame unavailable: ' + String(error.message).slice(0, 160); }
      const requests = events.slice(eventStart);
      const expectedCid = index ? '33401471275' : '33401604952';
      const playCid = requests.find(item => item.path === '/x/player/wbi/playurl')?.cid ?? null;
      if (progressed && playCid !== expectedCid) throw new Error('actual playback selected the wrong part');
      observations.push({part: expected, id: index ? 'av640417617' : 'BV1eY4y1W7Gd', url: src.href, fallback: true, content, video, progressed, playCid, requests});
    }
    await floor.screenshot({path: `docs/worklog/l184/bili-live-${browser.browserType().name()}-${width}.png`});
    await p.route('https://player.bilibili.com/player.html**', route => route.fulfill({status: 403, contentType: 'text/plain', body: 'synthetic unavailable'}));
    await p.reload();
    const restrictedFloor = p.locator('#post-' + receipt.postNumber);
    const denied = p.waitForResponse(response => response.url().startsWith('https://player.bilibili.com/player.html') && response.status() === 403);
    await restrictedFloor.locator('[data-bili-player]').first().click();
    await denied;
    const officialLink = restrictedFloor.locator('a[href="https://www.bilibili.com/video/BV1eY4y1W7Gd?p=2"]');
    if (!await officialLink.isVisible()) throw new Error('official link hidden after denial');
    let originalNavigation = null;
    try {
      await officialLink.click({noWaitAfter: true});
      await p.waitForURL(url => url.hostname === 'www.bilibili.com', {timeout: 12000, waitUntil: 'commit'});
      const destination = new URL(p.url());
      originalNavigation = {hostname: destination.hostname, path: destination.pathname, page: destination.searchParams.get('p')};
    } catch (error) { originalNavigation = {error: String(error.message).slice(0, 140)}; }
    results.push({browser: browser.browserType().name(), width, postNumber: receipt.postNumber, previewSources, previewProgressed, previewCid, observations, events, deniedPlayerStatus: 403, officialLinkVisible: true, originalNavigation});
    await context.close();
  }
  return results;
}
