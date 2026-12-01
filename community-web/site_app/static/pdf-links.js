document.querySelectorAll('.floor').forEach(floor => {
  const links = new Map(Array.from(floor.querySelectorAll('[data-pdf-content]'), item => [item.dataset.pdfContent, item.getAttribute('href')]));
  floor.querySelectorAll('[data-pdf-post-body] a[href]').forEach(link => {
    const viewer = links.get(link.getAttribute('href'));
    if (viewer) link.setAttribute('href', viewer);
  });
});
