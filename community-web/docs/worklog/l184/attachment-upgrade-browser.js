async page => {
  const base = 'http://127.0.0.1:18998', results = [];
  for (const width of [1100, 390]) {
    const guestContext = await page.context().browser().newContext({viewport: {width, height: 844}, acceptDownloads: true});
    const guest = await guestContext.newPage();
    await guest.goto(base + '/discussions/102?postNumber=3#post-3');
    await guest.locator('#post-3').getByRole('link', {name: '查看附件：合成图示.png'}).waitFor();
    const pdfLink = guest.locator('#post-3').getByRole('link', {name: '查看附件：合成讲义.pdf'});
    const pdfResponse = await guest.request.get(new URL(await pdfLink.getAttribute('href'), base).href);
    if (pdfResponse.status() !== 200 || !pdfResponse.headers()['content-disposition'].startsWith('inline')) throw new Error('old PDF');
    await guest.goto(base + '/discussions/102?postNumber=12#post-12');
    const downloadLink = guest.locator('#post-12').getByRole('link', {name: '查看附件：boundary.txt'});
    await downloadLink.waitFor();
    await guest.screenshot({path: `docs/worklog/l184/attachment-upgrade-${width}.png`});
    const [download] = await Promise.all([guest.waitForEvent('download'), downloadLink.click()]);
    if (download.suggestedFilename() !== 'boundary.txt' || await download.failure()) throw new Error('download failed');

    const authorContext = await page.context().browser().newContext({viewport: {width, height: 844}});
    const author = await authorContext.newPage();
    await author.goto(base + '/login?next=' + encodeURIComponent('/discussions/102?postNumber=13'));
    await author.locator('[name=email]').fill('lin.an@campus.example');
    await author.locator('[name=password]').fill('fixture-password');
    await author.locator('form[action="/login"] button[type="submit"]').click();
    const link = author.locator('#post-13').getByRole('link', {name: '查看附件：restricted.tex'});
    const privateHref = await link.getAttribute('href');
    if ((await guest.request.get(base + privateHref)).status() !== 404 ||
        (await author.request.get(base + privateHref)).status() !== 200) throw new Error('restricted attachment');
    results.push({width, oldImage: 'visible', oldPdf: 'inline', largeFile: 'downloaded', guestRestricted: 404, authorRestricted: 200});
    await guestContext.close();
    await authorContext.close();
  }
  return results;
}
