async page => {
  const base = 'http://127.0.0.1:18994', results = [];
  for (const [width, email] of [[1100, 'qiao.bei@outside.example'], [390, 'r@campus.example']]) {
    const context = await page.context().browser().newContext({viewport: {width, height: 844}});
    const p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply%3FpostNumber%3D3');
    const login = p.locator('form[action="/login"]');
    await login.locator('[name=email]').fill(email);
    await login.locator('[name=password]').fill('fixture-password');
    await login.getByRole('button', {name: '登录'}).click();
    if (!await p.locator('a[href="/discussions/102?postNumber=3#post-3"]').count() || !await p.locator('time[datetime]').count()) throw new Error('quoted floor');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('中文回复：若 \\(x>0\\)，则\n$$\nx^2>0\n$$\n');
    await input.evaluate(el => { el.focus(); el.setSelectionRange(el.value.length, el.value.length); });
    await p.locator('[data-emoji-menu] summary').click();
    await p.getByRole('button', {name: '圆规猫：证明完成'}).click();
    await p.locator('[data-file-input]').setInputFiles('docs/worklog/l184/samples/proof-sample.pdf');
    const file = p.locator('[data-file-list] li').filter({hasText: 'proof-sample.pdf'});
    await file.getByRole('button', {name: '插入正文'}).waitFor({state: 'visible'});
    await input.evaluate(el => { el.focus(); el.setSelectionRange(el.value.length, el.value.length); });
    await file.getByRole('button', {name: '插入正文'}).click();
    await input.fill((await input.inputValue()) + '\n[bili]BV1bU4y1c7it?p=2[/bili]');
    const draft = await input.inputValue();
    await p.reload();
    if (await input.inputValue() !== draft || !await p.locator('[data-file-list] li').filter({hasText: 'proof-sample.pdf'}).count()) throw new Error('draft recovery');
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.locator('.katex').first().waitFor({state: 'visible'});
    if (!await preview.locator('img.community-emoji').count() || !await preview.locator('[data-bili-player]').count()) throw new Error('mixed preview');
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表引用'}).click();
    const number = new URL(p.url()).searchParams.get('postNumber');
    if (!number || number === '3') throw new Error('new floor navigation');
    const floor = p.locator('#post-' + number);
    if (!await floor.locator('.katex').count() || !await floor.locator('img.community-emoji').count()) throw new Error('published formula or emoji');
    const pdf = floor.getByRole('link', {name: 'proof-sample.pdf'}).first();
    const pdfResponse = await context.request.get(base + await pdf.getAttribute('href'));
    if (pdfResponse.status() !== 200 || !pdfResponse.headers()['content-disposition'].startsWith('inline')) throw new Error('PDF preview response');
    await floor.locator('[data-bili-player]').click();
    const frame = await (await floor.locator('iframe.editor-bili-frame').elementHandle()).contentFrame();
    let advanced = false;
    try { await frame.waitForFunction(() => document.querySelector('video')?.currentTime > 1, null, {timeout: 12000}); advanced = true; } catch (_) {}
    if (!await floor.locator('a[href="https://www.bilibili.com/video/BV1bU4y1c7it?p=2"]').count()) throw new Error('Bili fallback');
    await p.screenshot({path: `docs/worklog/l184/writing-journey-${width}.png`, fullPage: true});
    results.push({width, chinese: true, quote: true, emoji: true, formula: true, draft: true, pdfInline: true, biliPart2Advanced: advanced});
    await context.close();
  }
  return results;
}
