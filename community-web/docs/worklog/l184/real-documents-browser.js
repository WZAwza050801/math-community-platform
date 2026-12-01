async page => {
  const base = 'http://127.0.0.1:18998', preview = 'http://127.0.0.1:18997';
  const root = 'C:/Users/31168/AppData/Local/Temp/community-l184-real-documents-v1';
  const results = [];
  for (const width of [1100, 390]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}, acceptDownloads: true});
    await context.route('**/*', route => {
      const host = new URL(route.request().url()).host;
      return host === '127.0.0.1:18998' || host === '127.0.0.1:18997' ? route.continue() : route.abort();
    });
    const p = await context.newPage();
    await p.goto(base + '/login?next=' + encodeURIComponent('/discussions/102/reply'));
    await p.locator('[name=email]').fill('lin.an@campus.example');
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button[type="submit"]').click();
    await p.locator('textarea[name=sourceMarkdown]').fill(`实际论文附件测试 ${width} ${Date.now()}`);
    await p.locator('[data-file-input]').setInputFiles([root + '/thesis-from-git.docx', root + '/thesis.tex']);
    await p.waitForFunction(() => {
      try { return JSON.parse(document.querySelector('[data-file-ids]').value).length === 2; } catch (_) { return false; }
    }, null, {timeout: 60000});
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL('**/discussions/102?postNumber=*');
    const number = new URL(p.url()).searchParams.get('postNumber');
    const floor = p.locator('#post-' + number);
    await floor.getByRole('link', {name: '查看附件：thesis-from-git.docx'}).waitFor();
    await p.screenshot({path: `docs/worklog/l184/real-documents-post-${width}.png`});
    for (const filename of ['thesis-from-git.docx', 'thesis.tex']) {
      const [download] = await Promise.all([p.waitForEvent('download'), floor.getByRole('link', {name: '查看附件：' + filename}).click()]);
      if (download.suggestedFilename() !== filename || await download.failure()) throw new Error('download failed: ' + filename);
    }
    await p.goto(preview + '/thesis-docx-with-assets.html');
    await p.waitForFunction(() => Array.from(document.images).every(image => image.complete));
    const docx = await p.evaluate(() => ({math: document.querySelectorAll('math').length,
      images: document.images.length, visibleImages: Array.from(document.images).filter(i => i.naturalWidth > 0).length}));
    if (docx.math !== 130 || docx.visibleImages !== 63) throw new Error('DOCX conversion lost expected elements');
    await p.screenshot({path: `docs/worklog/l184/docx-evaluation-${width}.png`});
    await p.goto(preview + '/thesis-tex-preview.html');
    await p.waitForFunction(() => Array.from(document.images).every(image => image.complete));
    const tex = await p.evaluate(() => ({math: document.querySelectorAll('math').length,
      images: document.images.length, visibleImages: Array.from(document.images).filter(i => i.naturalWidth > 0).length}));
    if (tex.math !== 131 || tex.visibleImages !== 0 || tex.images !== 63) throw new Error('TEX assessment differs');
    await p.screenshot({path: `docs/worklog/l184/tex-evaluation-${width}.png`});
    results.push({width, site: 'uploaded, published and downloaded', docx, tex});
    await context.close();
  }
  return results;
}
