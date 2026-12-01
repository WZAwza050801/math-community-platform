async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18936', results = [];
  const samples = [
    ['proof.lean', '-- 中文\ntheorem one_eq_one : 1 = 1 := by rfl\n'],
    ['proof.v', 'Theorem identity : forall n : nat, n = n. Proof. reflexivity. Qed.\n'],
    ['Proof.agda', 'module Proof where\nopen import Agda.Builtin.Nat\n'],
    ['Proof.thy', 'theory Proof imports Main begin\nlemma "x = x" by simp\nend\n'],
    ['factor.sage', 'R.<x> = PolynomialRing(QQ)\nprint(factor(x^2 - 1))\n'],
    ['factor.wl', 'Factor[x^2 - 1]\n'],
    ['solver.f90', 'program solver\nprint *, 1 + 1\nend program solver\n'],
    ['references.bib', '@article{sample, title={数学}}\n'],
  ];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}, acceptDownloads: true});
    const p = await context.newPage();
    await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
    await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
    await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
    await p.locator('form[action="/login"]').getByRole('button', {name: '登录'}).click();
    await p.waitForURL('**/discussions/102/reply');
    const input = p.locator('textarea[name=sourceMarkdown]');
    await input.fill('数学源码示例：\n');
    await p.locator('[data-file-input]').setInputFiles(samples.map(([name, value]) => ({
      name, mimeType: 'text/plain', buffer: Buffer.from(value, 'utf8'),
    })));
    await p.waitForFunction(() => document.querySelectorAll('[data-file-list] button').length === 16, null, {timeout: 30000});
    for (const [name] of samples) {
      const row = p.locator('[data-file-list] li').filter({hasText: name});
      await row.getByRole('button', {name: '插入正文'}).waitFor();
      await input.evaluate(el => { el.focus(); el.setSelectionRange(el.value.length, el.value.length); });
      await row.getByRole('button', {name: '插入正文'}).click();
      await input.press('Enter');
    }
    const source = await input.inputValue();
    if (!samples.every(([name]) => source.includes('[' + name + ']'))) throw new Error('source links missing');
    await p.waitForTimeout(500);
    await p.reload();
    if (await input.inputValue() !== source) throw new Error('draft source not restored');
    const uploaded = JSON.parse(await p.locator('[data-file-ids]').inputValue());
    if (uploaded.length !== samples.length) throw new Error('draft attachments not restored');
    await p.getByRole('button', {name: '整篇预览'}).click();
    const preview = p.locator('[data-preview-output]');
    await preview.waitFor({state: 'visible'});
    if (await preview.locator('a[href*="/api/v1/me/file-drafts/"]').count() !== samples.length) throw new Error('private preview links missing');
    await p.screenshot({path: `docs/worklog/l184/math-source-attachments-${browser.browserType().name()}-${width}-preview.png`});
    await p.getByRole('button', {name: '返回编辑'}).click();
    await p.getByRole('button', {name: '发表回复'}).click();
    await p.waitForURL(/\/discussions\/102\?postNumber=\d+/);
    const number = Number(new URL(p.url()).searchParams.get('postNumber'));
    const payload = await (await context.request.get(base + '/api/v1/discussions/102?postNumber=' + number)).json();
    const floor = payload.posts.find(post => post.postNumber === number);
    if (!floor || floor.sourceMarkdown.replace(/\r\n/g, '\n') !== source || floor.attachments.length !== samples.length) throw new Error('published source or attachments missing');
    for (const [name, value] of samples) {
      const file = floor.attachments.find(item => item.name === name);
      if (!file || file.mediaType !== 'text/plain') throw new Error('wrong attachment metadata: ' + name);
      const response = await context.request.get(base + file.contentPath);
      if (!response.ok() || !(await response.body()).equals(Buffer.from(value, 'utf8'))) throw new Error('download mismatch: ' + name);
      if (!response.headers()['content-disposition'].startsWith('attachment;')) throw new Error('unsafe disposition');
    }
    await p.screenshot({path: `docs/worklog/l184/math-source-attachments-${browser.browserType().name()}-${width}-published.png`});
    results.push({width, post: number, formats: samples.length, draftRestored: true, preview: true, byteIdentical: true});
    await context.close();
  }
  return results;
}
