async page => {
  const browser = page.context().browser();
  const results = [];
  for (const width of [1100, 390]) for (const colorScheme of ['light', 'dark']) {
    const context = await browser.newContext({viewport: {width, height: 844}, colorScheme});
    const p = await context.newPage();
    await p.goto('http://127.0.0.1:18931/login');
    await p.locator('[name=email]').fill('lin.an@campus.example');
    await p.locator('[name=password]').fill('fixture-password');
    await p.locator('form[action="/login"] button').click();
    for (const path of ['/account/bookmarks?sort=new', '/account/following?scope=author', '/account/notifications',
      '/account/bookmarks?cursor=bad', '/account/following?scope=author&cursor=bad', '/account/notifications?kind=mention']) {
      await p.goto('http://127.0.0.1:18931' + path);
      await p.locator('article[data-private-owner]').waitFor({state: 'visible'});
      const measured = await p.evaluate(() => {
        const components = v => (v.match(/[\d.]+/g) || []).map(Number);
        const luminosity = rgb => rgb.slice(0, 3).map(x => x / 255)
          .map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4)
          .reduce((sum, x, i) => sum + x * [.2126, .7152, .0722][i], 0);
        return Array.from(document.querySelectorAll('main a, main button, main input, main select, main h1, main h2, main h3, main label, main p, main span'))
          .filter(el => {
            const style = getComputedStyle(el), rect = el.getBoundingClientRect();
            return rect.width && rect.height && style.visibility === 'visible' && style.display !== 'none' &&
              !el.closest('[hidden],[disabled]') && (el.matches('input,select') || [...el.childNodes].some(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim()));
          }).map(el => {
            const style = getComputedStyle(el), fg = components(style.color);
            let node = el, bg;
            while (node) {
              const candidate = components(getComputedStyle(node).backgroundColor);
              if (candidate.length >= 3 && (candidate.length < 4 || candidate[3] === 1)) { bg = candidate; break; }
              node = node.parentElement;
            }
            if (!bg || fg.length < 3) return null;
            const a = luminosity(fg), b = luminosity(bg), ratio = (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
            const size = parseFloat(style.fontSize), weight = parseInt(style.fontWeight, 10);
            return {tag: el.tagName, text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 45),
              ratio: Math.round(ratio * 100) / 100, required: size >= 24 || (size >= 18.66 && weight >= 700) ? 3 : 4.5,
              fg: style.color, bg: `rgb(${bg.slice(0,3).join(', ')})`};
          }).filter(Boolean);
      });
      const low = measured.filter(item => item.ratio < item.required);
      const overflow = await p.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
      if (low.length || overflow) throw new Error(`${path} ${colorScheme} ${width}: ${JSON.stringify({low, overflow})}`);
      await p.locator('article[data-private-owner] .crumb a').focus();
      await p.keyboard.press('Tab');
      const focus = p.locator(':focus-visible').first();
      if (!await focus.count() || await focus.evaluate(el => getComputedStyle(el).outlineStyle) === 'none') {
        throw new Error(`${path} ${colorScheme}: no visible keyboard focus`);
      }
      if (!path.includes('cursor=bad') && !path.includes('kind=mention')) {
        await p.screenshot({path: `docs/worklog/l184/social-appearance-${browser.browserType().name()}-${path.includes('bookmarks') ? 'bookmarks' : path.includes('following') ? 'following' : 'notifications'}-${colorScheme}-${width}.png`});
      }
      if (path === '/account/following?scope=author') {
        const active = p.locator('.mode a[aria-current="page"]');
        await active.hover();
        const color = await active.evaluate(el => getComputedStyle(el).color);
        if (color !== 'rgb(255, 255, 255)') throw new Error(`${colorScheme} active tab hover: ${color}`);
      }
      results.push({width, colorScheme, path, checked: measured.length, low: low.slice(0, 25), overflow});
    }
    await context.close();
  }
  const noJs = await browser.newContext({javaScriptEnabled: false, viewport: {width: 390, height: 844}});
  const p = await noJs.newPage();
  await p.goto('http://127.0.0.1:18931/login');
  await p.locator('[name=email]').fill('lin.an@campus.example');
  await p.locator('[name=password]').fill('fixture-password');
  await p.locator('form[action="/login"] button').click();
  await p.goto('http://127.0.0.1:18931/account/following?scope=author');
  const activeColor = await p.locator('.mode a[aria-current="page"]').evaluate(el => ({
    foreground: getComputedStyle(el).color, background: getComputedStyle(el).backgroundColor,
  }));
  if (activeColor.foreground !== 'rgb(255, 255, 255)' || activeColor.background !== 'rgb(23, 100, 122)') {
    throw new Error(`no-JS light theme: ${JSON.stringify(activeColor)}`);
  }
  await noJs.close();
  results.push({noJs: 'light theme colors passed'});
  return results;
}
