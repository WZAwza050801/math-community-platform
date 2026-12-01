async page => {
  const base = 'http://127.0.0.1:18958', browser = page.context().browser(), results = [];
  const topics = browser.browserType().name() === 'firefox' ? [5003, 5004] : [5001, 5002];
  for (let index = 0; index < 2; index++) {
    const width = [1100, 390][index], topic = topics[index], secret = 'MIXED-PRIVATE-' + topic;
    const authorContext = await browser.newContext({viewport: {width, height: 844}}), p = await authorContext.newPage();
    async function login(target, email, next) {
      await target.goto(base + '/login?next=' + encodeURIComponent(next));
      await target.locator('form[action="/login"] [name=email]').fill(email);
      await target.locator('form[action="/login"] [name=password]').fill('fixture-password');
      await target.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    }
    await login(p, 'qiao.bei@outside.example', `/discussions/${topic}/reply`);
    await p.waitForURL(`**/discussions/${topic}/reply`);
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill(`[replyview]${secret}[/replyview]\n中文推导 \\(a^2+b^2=c^2\\)\n$$\nx^2+y^2=z^2\n$$\n`);
    await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
    await p.locator('[data-inline-quote-menu] summary').click();
    await p.locator('[data-inline-quote-url]').fill('/discussions/102?postNumber=2#post-2');
    await p.locator('[data-inline-quote-insert]').click();
    await p.waitForFunction(() => document.querySelector('textarea[name=sourceMarkdown]').value.includes(':floor[102:2:1]:'));
    await p.locator('[data-emoji-menu] summary').click();
    await p.locator('[data-emoji-grid] button').first().click();
    await p.locator('[data-editor-math] .editor-tools-menu').filter({hasText: '媒体'}).locator('summary').click();
    await p.locator('[data-math-template=bili]').click();
    await p.keyboard.insertText('BV1bU4y1c7it?p=2');
    await input.evaluate(el => {el.focus(); el.setSelectionRange(el.value.length, el.value.length);});
    const picker = p.locator('[data-file-input]');
    await picker.setInputFiles('C:/Users/31168/AppData/Local/Temp/community-l184-mixed-acceptance-v1.pdf');
    const pdfRow = p.locator('[data-file-list] li').filter({hasText: 'community-l184-mixed-acceptance-v1.pdf'});
    await pdfRow.getByRole('button', {name: '插入正文'}).waitFor();
    await picker.setInputFiles('D:/数学研究平台开发/community-web/site_app/static/emoji/compass-cat-wave.png');
    const imageRow = p.locator('[data-file-list] li').filter({hasText: 'compass-cat-wave.png'});
    await imageRow.getByRole('button', {name: '插入正文'}).waitFor();
    await pdfRow.getByRole('button', {name: '插入正文'}).click();
    await imageRow.getByRole('button', {name: '插入正文'}).click();
    const source = await input.inputValue(), attachments = JSON.parse(await p.locator('[data-file-ids]').inputValue());
    const pdf = attachments.find(item => item.mediaType === 'application/pdf');
    const image = attachments.find(item => item.mediaType === 'image/png');
    if (!pdf || !image || !source.includes('[bili]BV1bU4y1c7it?p=2[/bili]') || !source.includes(':emoji[compass-cat-wave]:')) throw new Error('mixed source incomplete');
    await p.reload();
    await p.waitForFunction(value => document.querySelector('textarea[name=sourceMarkdown]').value === value, source);
    await p.route('https://player.bilibili.com/**', route => route.fulfill({status: 200, contentType: 'text/html', body: '<title>synthetic player</title>'}));
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.locator('.katex').first().waitFor();
    if (await preview.locator('.katex').count() !== 2 || !(await preview.innerText()).includes(secret)) throw new Error('formula or author visibility');
    await preview.locator('a[href="/discussions/102?postNumber=2#post-2"]').waitFor();
    await preview.locator('img.community-emoji').waitFor();
    await preview.locator(`img[src="/api/v1/me/file-drafts/${image.id}/content"]`).waitFor();
    const pdfPath = `/api/v1/me/file-drafts/${pdf.id}/content`;
    await preview.locator(`a[href="${pdfPath}"]`).waitFor();
    const pdfResponse = await authorContext.request.get(base + pdfPath);
    if (!pdfResponse.ok() || !pdfResponse.headers()['content-disposition'].startsWith('inline')) throw new Error('draft PDF');
    await preview.locator('[data-bili-player]').click();
    const player = preview.locator('iframe');
    await player.waitFor();
    const playerUrl = new URL(await player.getAttribute('src'));
    if (playerUrl.searchParams.get('bvid') !== 'BV1bU4y1c7it' || playerUrl.searchParams.get('page') !== '2') throw new Error('Bili P2');
    await preview.locator('a[href="https://www.bilibili.com/video/BV1bU4y1c7it?p=2"]').waitFor();
    await p.screenshot({path: `docs/worklog/l184/mixed-acceptance-${browser.browserType().name()}-${width}.png`, fullPage: true});
    await p.getByRole('button', {name: '返回编辑'}).click();
    const intent = await p.locator('input[name=intentId]').inputValue();
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL('**/account/posts**');
    const receipt = await (await authorContext.request.get(base + '/api/v1/me/submissions/reply/' + encodeURIComponent(intent))).json();
    if (!receipt.found || receipt.state !== 'pending' || receipt.postNumber !== 2) throw new Error('author pending receipt ' + JSON.stringify(receipt));
    const guestContext = await browser.newContext({viewport: {width, height: 844}}), guest = await guestContext.newPage();
    let response = await guestContext.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`);
    if ((await response.text()).includes(secret) || (await guestContext.request.get(base + `/api/v1/attachments/${pdf.id}/content`)).status() !== 404) throw new Error('pending content visible');
    const staffContext = await browser.newContext({viewport: {width, height: 844}}), staff = await staffContext.newPage();
    await login(staff, 's1@campus.example', '/staff/replies');
    async function approve(number) {
      await staff.goto(base + '/staff/replies');
      const form = staff.locator(`form[action="/staff/replies/${topic}/${number}/approve"]`);
      await form.locator('textarea[name=reason]').fill('合成验收审核');
      await form.getByRole('button', {name: '通过并公开'}).click();
      await staff.waitForURL('**/staff/replies');
      await form.waitFor({state: 'detached'});
    }
    await approve(2);
    async function checkLocked(context, page) {
      const api = await context.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`);
      const data = await api.json(), post = data.posts.find(item => item.postNumber === 2);
      if (!post || JSON.stringify(post).includes(secret) || post.attachments.length ||
          (await context.request.get(base + `/api/v1/attachments/${pdf.id}/content`)).status() !== 404 ||
          (await context.request.get(base + `/api/v1/attachments/${image.id}/content`)).status() !== 404) throw new Error('locked projection');
      await page.goto(base + `/discussions/${topic}?postNumber=2`);
      if ((await page.content()).includes(secret)) throw new Error('locked HTML');
    }
    await checkLocked(guestContext, guest);
    const staffData = await (await staffContext.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`)).text();
    if (!staffData.includes(secret) || !(await staffContext.request.get(base + `/api/v1/attachments/${pdf.id}/content`)).ok()) throw new Error('staff cannot view');
    const readerContext = await browser.newContext({viewport: {width, height: 844}}), reader = await readerContext.newPage();
    await login(reader, 'wei.wei@campus.example', `/discussions/${topic}`);
    await checkLocked(readerContext, reader);
    await reader.goto(base + `/discussions/${topic}/reply?postNumber=2`);
    if ((await reader.locator('textarea[name=excerpt]').inputValue()).includes(secret)) throw new Error('locked quote leak');
    await reader.goto(base + `/discussions/${topic}/reply`);
    await reader.locator('textarea[name=sourceMarkdown]').fill('待审回复，用于验证公开后解锁。');
    const readerIntent = await reader.locator('input[name=intentId]').inputValue();
    await reader.getByRole('button', {name: '发表回复'}).click();
    await reader.waitForURL('**/account/posts**');
    const pending = await (await readerContext.request.get(base + '/api/v1/me/submissions/reply/' + encodeURIComponent(readerIntent))).json();
    if (!pending.found || pending.state !== 'pending' || pending.postNumber !== 3) throw new Error('reader pending receipt');
    await checkLocked(readerContext, reader);
    await approve(3);
    const unlockedResponse = await readerContext.request.get(base + `/api/v1/discussions/${topic}?postNumber=2`);
    const unlocked = (await unlockedResponse.json()).posts.find(item => item.postNumber === 2);
    if (!unlocked.sourceMarkdown.includes(secret) || unlocked.attachments.length !== 2 ||
        !(await readerContext.request.get(base + `/api/v1/attachments/${pdf.id}/content`)).ok() ||
        !(await readerContext.request.get(base + `/api/v1/attachments/${image.id}/content`)).ok()) throw new Error('public reply did not unlock');
    await reader.goto(base + `/discussions/${topic}/reply?postNumber=2`);
    if (!(await reader.locator('textarea[name=excerpt]').inputValue()).includes(secret)) throw new Error('unlocked quote missing');
    await checkLocked(guestContext, guest);
    results.push({width, topic, mixedPreview: true, restoredDraft: true, biliP2Stubbed: true, pdf: true,
      pendingPostReviewed: true, guestAndUnrepliedLocked: true, pendingReaderLocked: true, publicReaderUnlocked: true, quotesAndFiles: true});
    await authorContext.close(); await guestContext.close(); await staffContext.close(); await readerContext.close();
  }
  return results;
}
