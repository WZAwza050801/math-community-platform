async page => {
  const result = [];
  for (const context of page.context().browser().contexts()) {
    for (const p of context.pages()) {
      if (!p.url().includes('/discussions/102/reply')) continue;
      result.push({url: p.url(), body: await p.locator('textarea[name=sourceMarkdown]').inputValue().catch(() => ''),
        status: await p.locator('[data-file-status]').textContent().catch(() => ''),
        files: await p.locator('[data-file-list]').textContent().catch(() => '')});
    }
  }
  return result;
}
