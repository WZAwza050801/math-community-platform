(() => {
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-bili-player]');
    if (!button || button.disabled) return;
    let url;
    try { url = new URL(button.dataset.biliPlayer); } catch (_) { return; }
    const bvid = url.searchParams.get('bvid');
    const aid = url.searchParams.get('aid');
    const page = url.searchParams.get('page');
    if (url.protocol !== 'https:' || url.hostname !== 'player.bilibili.com' || url.port ||
        url.pathname !== '/player.html' || !/^[1-9][0-9]{0,3}$/.test(page || '') ||
        !((bvid && /^BV[0-9A-Za-z]{10}$/.test(bvid) && !aid) ||
          (aid && /^[1-9][0-9]{0,15}$/.test(aid) && !bvid))) return;
    const frame = document.createElement('iframe');
    frame.className = 'editor-bili-frame';
    frame.title = 'B站视频播放器';
    frame.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-presentation');
    frame.setAttribute('allow', 'autoplay; fullscreen; picture-in-picture');
    frame.setAttribute('allowfullscreen', '');
    frame.src = `https://player.bilibili.com/player.html?${bvid ? 'bvid=' + bvid : 'aid=' + aid}&page=${page}&autoplay=1`;
    button.before(frame);
    button.remove();
  });
})();
