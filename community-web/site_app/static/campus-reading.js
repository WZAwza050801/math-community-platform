// Recheck typeset widths after font swaps, chapter navigation and large-text changes.
document.addEventListener('DOMContentLoaded', () => {
  const prose = document.querySelector('.op [data-problem-statement-source]');
  const note = document.querySelector('.math-scroll-note');
  if (!prose || !note) return;

  function fit() {
    if (!prose.clientWidth) return;
    let wide = false;
    for (const box of prose.querySelectorAll('.problem-math-inline, .problem-math-display')) {
      const math = box.querySelector('.katex');
      if (!math) continue;
      if (box.classList.contains('problem-math-inline')) {
        const width = Array.from(math.getClientRects()).reduce((n, r) => n + r.width, 0);
        const line = box.closest('.problem-paragraph, .problem-prose-heading') || prose;
        box.classList.toggle('is-wide', width > line.clientWidth);
      }
      if (box.clientWidth && box.scrollWidth > box.clientWidth + 1) {
        wide = true;
        box.dataset.formulaScroll = '';
        box.tabIndex = 0;
        box.setAttribute('role', 'group');
        box.setAttribute('aria-label', '长公式，可左右滚动');
      } else if (box.hasAttribute('data-formula-scroll')) {
        for (const key of ['data-formula-scroll','tabindex','role','aria-label']) box.removeAttribute(key);
      }
    }
    note.hidden = !wide;
  }

  let frame;
  function schedule() {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(fit);
  }
  if (window.ResizeObserver) new ResizeObserver(schedule).observe(prose);
  new MutationObserver(schedule).observe(prose, {childList: true, attributes: true, attributeFilter: ['class']});
  window.addEventListener('resize', schedule);
  document.fonts?.ready.then(schedule);
  schedule();
});
