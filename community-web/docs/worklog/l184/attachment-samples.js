async page => {
  const context = await page.context().browser().newContext({viewport: {width: 1100, height: 844}, acceptDownloads: true});
  const p = await context.newPage();
  await p.goto('http://127.0.0.1:18996/login?next=%2Fdiscussions%2F102%2Freply');
  const login = p.locator('form[action="/login"]');
  await login.locator('[name=email]').fill('qiao.bei@outside.example');
  await login.locator('[name=password]').fill('fixture-password');
  await login.getByRole('button', {name: '登录'}).click();
  await p.locator('textarea[name=sourceMarkdown]').fill('实际样例：数学证明附件。');
  await p.locator('[data-file-input]').setInputFiles([
    'docs/worklog/l184/samples/proof-sample.pdf',
    'docs/worklog/l184/samples/proof-sample.docx',
    'docs/worklog/l184/samples/proof-sample.tex'
  ]);
  for (const name of ['proof-sample.pdf', 'proof-sample.docx', 'proof-sample.tex']) {
    await p.locator('[data-file-list] li').filter({hasText: name}).getByRole('button', {name: '插入正文'}).waitFor({state: 'visible'});
    await p.locator('[data-file-list] li').filter({hasText: name}).getByRole('button', {name: '插入正文'}).click();
  }
  await p.getByRole('button', {name: '发表回复'}).click();
  const responses = {};
  for (const name of ['proof-sample.pdf', 'proof-sample.docx', 'proof-sample.tex']) {
    const link = p.getByRole('link', {name, exact: true}).first();
    await link.waitFor({state: 'visible'});
    const response = await p.request.get('http://127.0.0.1:18996' + await link.getAttribute('href'));
    responses[name] = {status: response.status(), type: response.headers()['content-type'], disposition: response.headers()['content-disposition']};
    if (response.status() !== 200 || !responses[name].disposition.startsWith(name.endsWith('.pdf') ? 'inline' : 'attachment')) throw new Error('sample disposition: ' + name);
  }
  const docDownload = p.waitForEvent('download');
  await p.getByRole('link', {name: 'proof-sample.docx', exact: true}).first().click();
  const doc = await docDownload;
  const texDownload = p.waitForEvent('download');
  await p.getByRole('link', {name: 'proof-sample.tex', exact: true}).first().click();
  const tex = await texDownload;
  const pdfLink = await p.getByRole('link', {name: 'proof-sample.pdf', exact: true}).first().getAttribute('href');
  const pdfPage = await context.newPage();
  const pdfResponse = await pdfPage.goto('http://127.0.0.1:18996' + pdfLink);
  if (pdfResponse.status() !== 200 || !pdfResponse.headers()['content-type'].startsWith('application/pdf')) throw new Error('PDF inline response');
  await pdfPage.waitForTimeout(2500);
  await pdfPage.screenshot({path: 'docs/worklog/l184/pdf-browser.png'});
  await context.close();
  return {responses, downloaded: [doc.suggestedFilename(), tex.suggestedFilename()], pdfNavigation: true};
}
