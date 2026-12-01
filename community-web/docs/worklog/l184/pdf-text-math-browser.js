async page => {
  const browser = page.context().browser(), base = 'http://127.0.0.1:18924';
  const context = await browser.newContext({viewport: {width: 1100, height: 844}}), p = await context.newPage();
  await p.goto(base + '/login?next=%2Fdiscussions%2F102%2Freply');
  await p.locator('form[action="/login"] [name=email]').fill('qiao.bei@outside.example');
  await p.locator('form[action="/login"] [name=password]').fill('fixture-password');
  await Promise.all([p.waitForURL('**/discussions/102/reply'), p.locator('form[action="/login"] button').click()]);
  const filename = 'pdf-text-math-sample.pdf';
  await p.locator('[data-file-input]').setInputFiles('C:/Users/31168/AppData/Local/Temp/' + filename);
  const row = p.locator('[data-file-list] li').filter({hasText: filename});
  await row.getByRole('button', {name: '插入正文'}).waitFor();
  const id = JSON.parse(await p.locator('[data-file-ids]').inputValue()).find(file => file.name === filename).id;
  const viewer = await context.newPage();
  await viewer.goto(base + '/pdf-preview/draft/' + id);
  const layer = viewer.locator('[data-pdf-text-layer]');
  await layer.getByText('Synthetic mathematical reading sample.', {exact: false}).waitFor({timeout: 30000});
  await layer.getByText('Rotated text sample', {exact: false}).waitFor();
  if ((await layer.locator('img, script').count()) !== 0) throw new Error('PDF text created executable HTML');
  const extracted = await layer.evaluate(el => el.innerText);
  if (!extracted.includes('onerror=alert(1)')) throw new Error('synthetic HTML-like text not extracted');
  const rotated = await layer.getByText('Rotated text sample', {exact: false}).boundingBox();
  if (!rotated || rotated.height <= rotated.width) throw new Error('rotated text overlay is not rotated');
  await viewer.screenshot({path: `docs/worklog/l184/pdf-text-math-${browser.browserType().name()}.png`});
  await viewer.close();
  await row.getByRole('button', {name: '移除'}).click();
  await row.waitFor({state: 'detached'});
  await context.close();
  return {text: extracted, rotated: {width: rotated.width, height: rotated.height}};
}
