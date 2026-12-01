async page => {
  const context = await page.context().browser().newContext({viewport: {width: 1100, height: 844}}), p = await context.newPage();
  await p.goto('http://127.0.0.1:18967/login?next=%2Fdiscussions%2F102%2Freply');
  const login = p.locator('form[action="/login"]');
  await login.locator('[name=email]').fill('qiao.bei@outside.example');
  await login.locator('[name=password]').fill('fixture-password');
  await login.getByRole('button', {name: '登录'}).click();
  await p.locator('textarea[name=sourceMarkdown]').fill('[video]http://127.0.0.1:18968/sample.webm[/video]\n\n[audio]http://127.0.0.1:18968/sample.wav[/audio]');
  await p.getByRole('button', {name: '整篇预览'}).click();
  const root = p.locator('[data-preview-output]'); await root.waitFor({state: 'visible'});
  const results = [];
  for (const tag of ['video', 'audio']) {
    const media = root.locator(tag);
    await media.scrollIntoViewIfNeeded();
    const box = await media.boundingBox();
    const offset = tag === 'video' && page.context().browser().browserType().name() === 'chromium' ? 48 : 18;
    await media.click({position: {x: 25, y: box.height - offset}});
    await p.waitForTimeout(900);
    results.push({tag, box, state: await media.evaluate(el => ({paused: el.paused, currentTime: el.currentTime, readyState: el.readyState, error: el.error && el.error.code}))});
  }
  await p.screenshot({path: `docs/worklog/l184/native-diagnostic-${page.context().browser().browserType().name()}.png`, fullPage: true});
  await context.close();
  return results;
}
