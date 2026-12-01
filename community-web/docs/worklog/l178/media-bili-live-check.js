async page => {
  await page.unroute('https://player.bilibili.com/**');
  const events = [];
  page.on('response', response => {
    if (response.url().startsWith('https://player.bilibili.com/player.html'))
      events.push({ status: response.status(), url: response.url() });
  });
  page.on('requestfailed', request => {
    if (request.url().startsWith('https://player.bilibili.com/player.html'))
      events.push({ error: request.failure()?.errorText, url: request.url() });
  });
  await page.goto('http://127.0.0.1:18978/discussions/102/reply');
  await page.locator('textarea[name="sourceMarkdown"]').fill('[bili]av113229984501716?p=2[/bili]');
  await page.locator('[data-preview-toggle]').click();
  await page.locator('[data-preview-output] [data-bili-player]').click();
  await page.waitForTimeout(10000);
  const frame = page.frames().find(item => item.url().includes('player.bilibili.com'));
  let body = null;
  let videos = [];
  try { body = frame ? (await frame.locator('body').innerText()).slice(0, 500) : null; } catch (_) {}
  let clickError = null;
  try {
    if (frame && await frame.locator('video').count()) {
      const player = page.locator('[data-preview-output] iframe');
      const box = await player.boundingBox();
      await player.click({ position: { x: box.width / 2, y: box.height / 2 }, timeout: 4000 });
      await page.waitForTimeout(3000);
    }
  } catch (error) { clickError = String(error).slice(0, 300); }
  try { videos = frame ? await frame.locator('video').evaluateAll(items => items.map(video => ({ paused: video.paused, readyState: video.readyState, currentTime: video.currentTime, duration: video.duration, error: video.error?.message || null }))) : []; } catch (_) {}
  return { events, frameUrl: frame?.url() || null, body, videos, clickError };
}
