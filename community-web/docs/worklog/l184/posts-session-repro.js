async page => {
  const browser = page.context().browser(), context = await browser.newContext({viewport: {width: 1100, height: 844}});
  const a = await context.newPage(), b = await context.newPage(), base = 'http://127.0.0.1:18929';
  async function login(p, email, next) {
    await p.goto(base + '/login?next=' + encodeURIComponent(next));
    await p.locator('[name=email]').fill(email);
    await p.locator('[name=password]').fill('fixture-password');
    await Promise.all([p.waitForURL(base + next), p.locator('form[action="/login"] button').click()]);
  }
  await login(a, 'lin.an@campus.example', '/account/posts');
  await a.getByText('PRIVATE-REVIEW-REASON', {exact: false}).waitFor();
  await a.locator('textarea[name=sourceMarkdown]').fill('UNSUBMITTED-REVISION');
  await login(b, 'qiao.bei@outside.example', '/account');
  await a.bringToFront();
  await a.waitForTimeout(600);
  const exposed = await a.getByText('PRIVATE-REVIEW-REASON', {exact: false}).isVisible();
  const replyExposed = await a.getByText('PRIVATE-PENDING-REPLY', {exact: false}).isVisible();
  const draftVisible = await a.locator('textarea[name=sourceMarkdown]').isVisible();
  await context.close();
  if (!exposed || !replyExposed || !draftVisible) throw new Error('Expected old page to reproduce stale private content');
  return {oldReasonVisible: exposed, oldPendingReplyVisible: replyExposed, oldDraftVisible: draftVisible};
}
