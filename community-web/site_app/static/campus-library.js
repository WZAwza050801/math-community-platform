document.addEventListener('DOMContentLoaded', () => {
  const bar = document.querySelector('.lib-tools');
  const body = document.querySelector('[data-problem-statement-source]');
  if (!bar || !body) return;
  const menu = bar.querySelector('select');
  const button = bar.querySelector('button');
  const headings = body.querySelectorAll('.problem-prose-heading');
  const title = document.getElementById('problem-statement');
  const pageTitle = document.querySelector('.op-hero h1');
  if (title && pageTitle && title.textContent.trim() === pageTitle.textContent.trim()) {
    title.textContent = '问题陈述';
  }
  headings.forEach((heading, n) => {
    heading.id = 'reading-section-' + (n + 1);
    heading.tabIndex = -1;
    menu.add(new Option(heading.textContent.trim().slice(0, 45), heading.id));
  });
  menu.hidden = !headings.length;
  menu.addEventListener('change', () => {
    const target = document.getElementById(menu.value);
    if (target) {
      target.focus({preventScroll: true});
      target.scrollIntoView({block: 'start'});
      menu.selectedIndex = 0;
    }
  });
  button.addEventListener('click', () => {
    const large = body.classList.toggle('lib-large');
    button.setAttribute('aria-pressed', String(large));
    button.textContent = large ? '标准字号' : '大字阅读';
    window.dispatchEvent(new Event('resize'));
  });
  bar.hidden = false;
});
