async page => {
  const browser = page.context().browser(), results = [], base = 'http://127.0.0.1:18967';
  const samples = [
    {tag: 'video', label: '视频', file: 'sample.webm'}, {tag: 'video', label: '视频', file: 'sample.mp4'},
    {tag: 'audio', label: '音频', file: 'sample.wav'}, {tag: 'audio', label: '音频', file: 'sample.mp3'}
  ];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill(`本机媒体验收 ${browser.browserType().name()} ${width} ${Date.now()}\n`);
    await input.press('End');
    for (const sample of samples) {
      const menu = p.locator('[data-editor-math] details').filter({has: p.locator('summary', {hasText: '媒体'})});
      await menu.locator('summary').click();
      await menu.getByRole('button', {name: sample.label, exact: true}).click();
      await p.keyboard.insertText('http://127.0.0.1:18968/' + sample.file);
      await input.press('End'); await input.press('Enter');
    }
    const text = await input.inputValue();
    for (const sample of samples) {
      if (!text.includes(`[${sample.tag}]http://127.0.0.1:18968/${sample.file}[/${sample.tag}]`)) throw new Error('toolbar inserted invalid source: ' + sample.file);
    }
    await input.press('End');
    await p.keyboard.insertText('[audio]http://127.0.0.1:18968/missing.mp3[/audio]');
    const completeText = await input.inputValue();

    async function playAll(root) {
      const observed = [];
      for (const sample of samples) {
        const url = 'http://127.0.0.1:18968/' + sample.file;
        const media = root.locator(`${sample.tag}[src="${url}"]`);
        if (await media.count() !== 1 || await root.locator(`a[href="${url}"]`).count() < 1) throw new Error('player or fallback missing: ' + sample.file);
        await media.scrollIntoViewIfNeeded();
        const before = await media.evaluate(el => ({paused: el.paused, currentTime: el.currentTime}));
        if (!before.paused || before.currentTime !== 0) throw new Error('unexpected autoplay: ' + sample.file);
        const box = await media.boundingBox();
        const offset = sample.tag === 'video' && browser.browserType().name() === 'chromium' ? 48 : 18;
        await media.click({position: {x: 25, y: box.height - offset}});
        try {
          await p.waitForFunction(el => el.currentTime > 0.2 && !el.paused, await media.elementHandle(), {timeout: 10000});
        } catch (_) {
          throw new Error('native playback failed: ' + sample.file + ' ' + JSON.stringify(await media.evaluate(el => ({paused: el.paused, time: el.currentTime, error: el.error && el.error.code, readyState: el.readyState}))));
        }
        observed.push({file: sample.file, ...(await media.evaluate(el => ({time: el.currentTime, readyState: el.readyState, error: el.error && el.error.code})))});
      }
      const overflow = await p.evaluate(() => ({viewport: innerWidth, document: document.documentElement.scrollWidth}));
      if (overflow.document > overflow.viewport) throw new Error('horizontal page overflow: ' + JSON.stringify(overflow));
      return observed;
    }

    async function checkMissing(root) {
      const url = 'http://127.0.0.1:18968/missing.mp3';
      const media = root.locator(`audio[src="${url}"]`);
      await media.scrollIntoViewIfNeeded();
      const box = await media.boundingBox();
      await media.click({position: {x: 25, y: box.height - 18}});
      await p.waitForFunction(el => el.error !== null, await media.elementHandle(), {timeout: 10000});
      if (!await root.locator(`a[href="${url}"]`).last().isVisible()) throw new Error('fallback disappeared after failed media');
      return await media.evaluate(el => ({errorCode: el.error.code, paused: el.paused}));
    }

    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]'); await preview.waitFor({state: 'visible'});
    const previewPlayback = await playAll(preview);
    const previewMissing = await checkMissing(preview);
    await p.getByRole('button', {name: '返回编辑'}).click();
    if (await input.inputValue() !== completeText) throw new Error('preview changed source');
    await p.getByRole('button', {name: '发表回复'}).click();
    const floorId = new URL(p.url()).searchParams.get('postNumber');
    if (!floorId) throw new Error('published floor missing');
    const floor = p.locator('#post-' + floorId);
    const publishedPlayback = await playAll(floor);
    const publishedMissing = await checkMissing(floor);
    await floor.screenshot({path: `docs/worklog/l184/native-media-${browser.browserType().name()}-${width}.png`});
    results.push({width, toolbarAndSource: true, fallbackLinks: true, noAutoplay: true,
      previewPlayback, publishedPlayback, previewMissing, publishedMissing, noPageOverflow: true});
    await context.close();
  }
  return {browser: browser.browserType().name(), version: browser.version(), results};
}
