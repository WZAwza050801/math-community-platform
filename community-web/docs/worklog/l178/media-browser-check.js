async page => {
  const requests = [];
  await page.route('https://example.org/**', route => route.abort());
  await page.route('https://player.bilibili.com/**', route => {
    requests.push(route.request().url());
    return route.fulfill({ status: 200, contentType: 'text/html', body: '<p>本地播放器桩</p>' });
  });
  const textarea = page.locator('textarea[name="sourceMarkdown"]');
  const assert = (value, message) => { if (!value) throw new Error(message); };
  await page.setViewportSize({ width: 1100, height: 800 });
  await textarea.fill('https://example.org/a.png');
  await textarea.evaluate(el => el.setSelectionRange(0, el.value.length));
  await page.locator('[data-math-template="image"]').click();
  assert(await textarea.inputValue() === '![图片](https://example.org/a.png)', 'image insertion');
  await page.locator('[data-editor-history="undo"]').click();
  assert(await textarea.inputValue() === 'https://example.org/a.png', 'image undo');
  const source = '中文混排 \\(x+1\\) ![图](https://example.org/a.png) [video]https://example.org/a.mp4[/video] [audio]https://example.org/a.mp3[/audio] [bili]BV1bU4y1c7it?p=2[/bili]';
  await textarea.fill(source);
  await page.locator('[data-preview-toggle]').click();
  await page.locator('[data-preview-output] .editor-bili button').waitFor();
  assert(await page.locator('[data-preview-output] img').count() === 1, 'preview image');
  assert(await page.locator('[data-preview-output] video').count() === 1, 'preview video');
  assert(await page.locator('[data-preview-output] audio').count() === 1, 'preview audio');
  assert(requests.length === 0, 'player loaded before click');
  await page.locator('[data-preview-output] .editor-bili button').click();
  await page.waitForTimeout(200);
  assert(requests.length === 1 && requests[0].includes('page=2'), 'player part');
  assert(await page.locator('[data-preview-output] .editor-bili a').getAttribute('href') === 'https://www.bilibili.com/video/BV1bU4y1c7it?p=2', 'original part link');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: 'docs/worklog/l178/media-preview-mobile.png', fullPage: true });
  await page.locator('[data-preview-toggle]').click();
  assert(await textarea.inputValue() === source, 'preview lost source');
  await page.getByRole('button', { name: '发表回复' }).click();
  await page.waitForURL('**/discussions/102**');
  const post = page.locator('.floor').filter({ hasText: '中文混排' }).last();
  assert(await post.locator('video').count() === 1 && await post.locator('audio').count() === 1, 'published media');
  assert((await post.locator('[data-bili-player]').getAttribute('data-bili-player')).includes('page=2'), 'published part');
  return { viewport: [1100, 390], playerRequests: requests, published: true, actualBiliPlayback: false };
}
