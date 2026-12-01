async page => {
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    const playerResponses = [];
    p.on('response', response => { if (response.url().startsWith('https://player.bilibili.com/player.html')) playerResponses.push(response.status()); });
    await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill('qiao.bei@outside.example');
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    await p.locator('textarea[name=sourceMarkdown]').fill('媒体测试 [bili]BV1bU4y1c7it?p=2[/bili] [bili]av675829674[/bili] [仓库](https://github.com/discourse/discourse)');
    await p.getByRole('button', {name: '整篇预览'}).click();
    await p.locator('[data-preview-output]').waitFor({state: 'visible'});
    const preview = p.locator('[data-preview-output]');
    if (await preview.locator('[data-bili-player]').count() !== 2) throw new Error('preview player buttons');
    if (!await preview.locator('a[href="https://www.bilibili.com/video/BV1bU4y1c7it?p=2"]').count()) throw new Error('fallback link');
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    const floorId = new URL(p.url()).searchParams.get('postNumber');
    const floor = p.locator('#post-' + floorId);
    const buttons = floor.locator('[data-bili-player]');
    if (await buttons.count() !== 2) throw new Error('published player buttons');
    if (await floor.locator('iframe.editor-bili-frame').count()) throw new Error('player loaded before click');
    await buttons.first().click();
    const frame = floor.locator('iframe.editor-bili-frame');
    await frame.waitFor({state: 'visible'});
    const src = await frame.getAttribute('src');
    if (!src.includes('bvid=BV1bU4y1c7it') || !src.includes('page=2') || !src.includes('autoplay=1')) throw new Error('part 2 player URL');
    if (!(await floor.locator('[data-bili-player]').first().getAttribute('data-bili-player')).includes('page=1')) throw new Error('default part');
    if (!await floor.locator('a[href="https://www.bilibili.com/video/BV1bU4y1c7it?p=2"]').count()) throw new Error('fallback link removed');
    await p.waitForTimeout(2000);
    await floor.screenshot({path: `docs/worklog/l184/bili-player-${width}.png`});
    let playerText = '', videoElements = 0, playback = null, beforeClick = null, controls = [], documentInfo = null, advanced = false;
    try {
      const player = await (await frame.elementHandle()).contentFrame();
      documentInfo = await player.evaluate(() => ({title: document.title, contentType: document.contentType, bodyChildren: [...document.body.children].map(node => node.tagName)}));
      playerText = (await player.locator('body').innerText({timeout: 3000})).slice(0, 180);
      videoElements = await player.locator('video').count();
      controls = await player.locator('button,[role=button]').evaluateAll(nodes => nodes.slice(0, 15).map(node => ({label: node.getAttribute('aria-label') || node.getAttribute('title') || node.textContent.trim().slice(0, 40)})));
      if (videoElements) {
        beforeClick = await player.locator('video').first().evaluate(video => ({paused: video.paused, currentTime: video.currentTime, readyState: video.readyState, controls: video.controls}));
        try { await player.waitForFunction(() => document.querySelector('video')?.currentTime > 1, null, {timeout: 12000}); advanced = true; } catch (_) {}
        playback = await player.locator('video').first().evaluate(video => ({paused: video.paused, currentTime: video.currentTime, readyState: video.readyState, error: video.error && video.error.code, duration: video.duration, width: video.videoWidth, height: video.videoHeight}));
      }
    } catch (_) { playerText = '播放器内容未能读取'; }
    results.push({width, preview: true, part2PlayerUrl: src, defaultPart1: true, fallbackLink: true, playerHttpStatuses: playerResponses, videoElements, playerText, beforeClick, playback, advanced, controls, documentInfo});
    await context.close();
  }
  return results;
}
