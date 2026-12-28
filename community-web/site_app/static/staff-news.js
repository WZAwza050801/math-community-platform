/* P34：真实确认发布／撤下；无 JavaScript 时原表单仍可原生提交。 */
(() => {
  'use strict';
  document.querySelectorAll('form[data-news-action]').forEach((form) => {
    form.dataset.newsConfirmReady = 'true';
    form.addEventListener('submit', (event) => {
      if (form.dataset.newsConfirmed === 'true') return;
      const withdrawing = form.dataset.newsAction === 'withdraw';
      const title = form.dataset.newsTitle || '这篇稿件';
      const message = withdrawing
        ? `确认撤下“${title}”？撤下后公开列表不再显示，公开详情将关闭。`
        : `确认发布“${title}”？发布后公开列表和详情会显示这篇稿件。`;
      if (!window.confirm(message)) {
        event.preventDefault();
        return;
      }
      form.dataset.newsConfirmed = 'true';
    });
  });
})();
