async page => {
  const browser = page.context().browser(), results = [];
  for (const width of [1100, 390]) {
    const context = await browser.newContext({viewport: {width, height: 844}}), p = await context.newPage();
    const home = await p.goto('https://www.cc98.org/', {waitUntil: 'domcontentloaded', timeout: 15000});
    await p.getByRole('link', {name: '登录', exact: true}).waitFor({state: 'visible'});
    const homeTitle = await p.title();
    await p.goto('https://www.cc98.org/topic/4970959', {waitUntil: 'domcontentloaded', timeout: 15000});
    await p.getByText('您当前未登录', {exact: true}).waitFor({state: 'visible', timeout: 15000});
    const editorInputs = await p.locator('textarea,[contenteditable=true]').count();
    if (editorInputs) throw new Error('unexpected editor input on guest error page');
    await p.screenshot({path: `docs/worklog/l184/cc98-guest-${browser.browserType().name()}-${width}.png`, fullPage: true});
    results.push({width, homeStatus: home.status(), homeTitle, topicRequiresLogin: true, editorInputs});
    await context.close();
  }
  return {browser: browser.browserType().name(), version: browser.version(), proxy: 'direct for this isolated browser only', results};
}
