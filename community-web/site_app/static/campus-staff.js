// Keep the decision buttons on the existing server-validated forms.
document.querySelectorAll('.staff-topic-review, .staff-correction-review').forEach(form => {
  const reason = form.elements.namedItem('reason');
  if (!reason) return;
  reason.addEventListener('input', () => reason.setCustomValidity(''));
  form.addEventListener('submit', event => {
    if (event.submitter?.value === 'return' && !reason.value.trim()) {
      event.preventDefault();
      reason.setCustomValidity('退回时请写明需要修改的地方。');
      reason.reportValidity();
      reason.setCustomValidity('');
    }
  });
});
