async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18939', results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    await p.goto(base + '/login?next=%2Faccount');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/account');
    for (const quoted of [false, true]) {
      await p.goto(base + '/discussions/102/reply' + (quoted ? '?postNumber=3' : ''));
      if (quoted && (!await p.locator('time[datetime]').count() || !await p.locator('a[href="/discussions/102?postNumber=3#post-3"]').count())) throw new Error('quote metadata missing');
      const marker = `INDENT-CODE-${browser.browserType().name()}-${width}-${quoted ? 'quote' : 'reply'}`;
      const secret = 'INDENT-SECRET-' + width + '-' + (quoted ? 'quote' : 'reply');
      const source = `${quoted ? '前文\u2028续行\n\n' : ''}    print("$$${marker}$$")\n    print(r"\\(literal\\)")\n\n中文公式 \\(x+1\\)\n\n[replyview]\n\n    print("$$${secret}$$")\n\n[/replyview]`;
      const input = p.locator('textarea[name=sourceMarkdown]');
      await input.fill(source);
      const preview = await p.evaluate(async text => (await (await fetch('/api/v1/content/preview', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({sourceMarkdown: text})})).json()).blocks, source);
      if (preview.filter(item => item.type === 'code').length !== 2) throw new Error('preview block structure');
      await p.getByRole('button', {name: '整篇预览'}).click();
      const output = p.locator('[data-preview-output]');
      await output.waitFor({state: 'visible'});
      if (await output.locator('pre.code-block').count() !== 2 || await output.locator('.formula-scroll').count() !== 1) throw new Error('preview math/code confusion');
      await p.getByRole('button', {name: '返回编辑'}).click();
      await p.reload();
      if (await input.inputValue() !== source) throw new Error('draft did not restore exact source');
      await p.getByRole('button', {name: quoted ? '发表引用' : '发表回复'}).click();
      await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
      const number = Number(new URL(p.url()).searchParams.get('postNumber'));
      const floor = p.locator('#post-' + number);
      if (await floor.locator('pre.code-block').count() !== 2 || await floor.locator('.formula-scroll').count() !== 1) throw new Error('published math/code confusion');
      const ownResponse = await context.request.get(base + '/api/v1/discussions/102?postNumber=' + number);
      const ownPost = (await ownResponse.json()).posts.find(post => post.postNumber === number);
      if (!ownPost || ownPost.sourceMarkdown.replace(/\r\n/g, '\n') !== source || JSON.stringify(ownPost.blocks) !== JSON.stringify(preview)) throw new Error('saved source or blocks differ from preview');
      const guest = await browser.newContext({viewport: {width, height: 844}});
      const guestResponse = await guest.request.get(base + '/api/v1/discussions/102?postNumber=' + number);
      const guestPost = (await guestResponse.json()).posts.find(post => post.postNumber === number);
      if (!guestPost || JSON.stringify(guestPost).includes(secret) || !guestPost.blocks.some(block => block.type === 'code' && block.text.includes(marker))) throw new Error('guest projection differs');
      await p.screenshot({path: `docs/worklog/l184/indent-code-unicode-${browser.browserType().name()}-${width}-${quoted ? 'quote' : 'reply'}.png`});
      await guest.close();
      results.push({width, quoted, number, preview: true, draft: true, source: true, guest: true});
    }
    await context.close();
  }
  return results;
}
