async page => {
  const p = await page.context().browser().newPage({viewport: {width: 390, height: 844}});
  await p.goto('http://127.0.0.1:18947/users/qiao-bei');
  const obj = p.locator('.public-profile__avatar object');
  await obj.waitFor();
  const response = p.waitForResponse(r => r.url().includes('/users/nonexistent/avatar.png'));
  await obj.evaluate(el => { el.data = '/users/nonexistent/avatar.png'; });
  const status = (await response).status();
  await p.locator('.public-profile__avatar').screenshot({path: `docs/worklog/l184/avatar-fallback-diagnostic-${page.context().browser().browserType().name()}.png`});
  const result = {status, text: await p.locator('.public-profile__avatar').innerText(), html: await p.locator('.public-profile__avatar').innerHTML()};
  await p.close();
  return result;
}
