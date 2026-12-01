async page => {
  const base = 'https://127.0.0.1:18965', results = [];
  for (const width of [1100, 390]) {
    const marker = `浏览器演示引用 ${width}`;
    await page.setViewportSize({width, height: 844});
    await page.goto(base + '/staff/replies');
    const section = page.locator('section').filter({hasText: marker});
    await section.waitFor();
    const action = await section.locator('form').getAttribute('action');
    const floor = Number(action.match(/\/staff\/replies\/2\/(\d+)\/approve/)[1]);
    await section.locator('textarea[name=reason]').fill('私有演示回复审核');
    await section.getByRole('button', {name: '通过并公开'}).click();
    await page.locator('section').filter({hasText: marker}).waitFor({state: 'detached'});
    results.push({width, floor, approved: true});
  }
  return results;
}
