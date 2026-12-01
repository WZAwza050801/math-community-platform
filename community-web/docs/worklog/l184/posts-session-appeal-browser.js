async page => {
  const base = 'http://127.0.0.1:18929', browser = page.context().browser();
  const check = (v, m) => { if (!v) throw new Error(m); };
  const results = [];
  async function login(p, email, next = '/account') {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  for (const width of [1100, 390]) {
    const c = await browser.newContext({viewport: {width, height: 844}});
    const a = await c.newPage(), b = await c.newPage();
    await login(a, 'qiao.bei@outside.example', '/account/reputation');
    await a.getByText('PRIVATE-REPUTATION-REASON').waitFor();
    const draft = '<script>window.draftExecuted=true</script> 中文申诉理由';
    const originalToken = await a.locator('form[action="/account/appeals"] input[name=appealCsrf]').inputValue();
    await a.locator('form[action="/account/appeals"] textarea').fill(draft);
    await login(b, 'lin.an@campus.example');
    await a.bringToFront();
    await a.getByText('当前账号已变化，请重新打开风评与申诉。').waitFor();
    const recover = a.getByRole('button', {name: '核对原账号并找回申诉'});
    await recover.waitFor({timeout: 3000});
    await recover.click();
    await a.getByText('当前账号已变化，请重新打开风评与申诉。').waitFor();
    check(await a.locator('[data-private-draft-result]').isHidden(), 'wrong user saw draft');

    await login(b, 'qiao.bei@outside.example');
    await a.bringToFront();
    await a.route('**/api/v1/me/notifications/summary', route => route.abort(), {times: 1});
    await recover.click();
    await a.getByText('暂时无法核对原账号，申诉文字仍已隐藏。').waitFor();
    check(await a.locator('[data-private-draft-result]').isHidden() && await recover.isVisible(), 'failure did not keep retry safe');
    await a.unrouteAll({behavior: 'wait'});
    let captured;
    await a.route('**/api/v1/me/notifications/summary', async route => {
      const response = await route.fetch();
      captured = true;
      await new Promise(resolve => setTimeout(resolve, 1000));
      await route.fulfill({response}).catch(() => {});
    }, {times: 1});
    await recover.click();
    await a.waitForFunction(() => document.querySelector('[data-private-session-status]')?.getAttribute('aria-busy') === 'true');
    await login(b, 'lin.an@campus.example');
    await a.bringToFront();
    await a.waitForTimeout(1300);
    check(captured && await a.locator('[data-private-draft-result]').isHidden(), 'stale successful response exposed draft');
    await a.unrouteAll({behavior: 'wait'});

    await login(b, 'qiao.bei@outside.example');
    await a.bringToFront();
    await recover.click();
    const result = a.locator('[data-private-draft-result]');
    await result.waitFor();
    check(await result.locator('textarea').inputValue() === draft, 'draft changed');
    check(await a.locator('[data-private-owner]').isHidden(), 'old decision and form revealed');
    check(await a.evaluate(() => !window.draftExecuted), 'draft ran as script');
    check(await a.locator('[data-private-session-reopen]').getAttribute('target') === '_blank', 'reopen would replace draft tab');
    await result.screenshot({path: `docs/worklog/l184/posts-session-appeal-${browser.browserType().name()}-${width}.png`});
    await result.locator('textarea').focus();
    await a.keyboard.press('Control+A');
    check(await result.locator('textarea').evaluate(el => el.selectionStart === 0 && el.selectionEnd === el.value.length), 'keyboard selection failed');
    const popupPromise = a.waitForEvent('popup');
    await a.locator('[data-private-session-reopen]').click();
    const popup = await popupPromise;
    await popup.waitForURL(base + '/account/reputation');
    await popup.getByText('PRIVATE-REPUTATION-REASON').waitFor();
    const newToken = await popup.locator('form[action="/account/appeals"] input[name=appealCsrf]').inputValue();
    check(newToken !== originalToken, 'fresh page retained stale token');
    await popup.close();
    await login(b, 'lin.an@campus.example');
    await a.bringToFront();
    await a.waitForTimeout(300);
    check(await result.isHidden(), 'restored draft visible after switching away');
    await b.goto(base + '/account');
    await Promise.all([b.waitForURL(base + '/'), b.locator('form[action="/logout"] button').click()]);
    await a.bringToFront();
    await recover.click();
    await a.getByText('登录已失效，请重新打开风评与申诉。').waitFor();
    check(await result.isHidden() && await recover.isVisible(), 'logged-out user saw draft');
    results.push({width, wrongUser: 'hidden', staleResponse: 'hidden', ownerDraft: 'preserved', switchedAgain: 'hidden'});
    await c.close();
    const empty = await browser.newContext({viewport: {width, height: 844}});
    const x = await empty.newPage(), y = await empty.newPage();
    await login(x, 'qiao.bei@outside.example', '/account/reputation');
    await x.getByText('PRIVATE-REPUTATION-REASON').waitFor();
    await login(y, 'lin.an@campus.example');
    await x.bringToFront();
    await x.getByText('当前账号已变化，请重新打开风评与申诉。').waitFor();
    check(await x.locator('[data-private-draft-recover]').isHidden(), 'empty form offered a recovery');
    await empty.close();
  }
  return results;
}

