// A rotating projection of the Lorenz flow. Only the public welcome screen loads it.
(() => {
  const canvas = document.getElementById('orbit');
  const button = document.getElementById('motion');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const step = 0.006;
  const paths = [];
  let x = 0.1, y = 0, z = 0;
  // Midpoint integration. Build the trajectory once, then project it at a capped frame rate.
  for (let i = 0; i < 10200; i++) {
    const mx = x + step * 5 * (y - x);
    const my = y + step / 2 * (x * (28 - z) - y);
    const mz = z + step / 2 * (x * y - 8 / 3 * z);
    x += step * 10 * (my - mx);
    y += step * (mx * (28 - mz) - my);
    z += step * (mx * my - 8 / 3 * mz);
    if (i >= 2000 && i % 2 === 0) paths.push([x, y, z - 25]);
  }

  let width, height, ratio, frame, elapsed = 0, prev = 0;
  let paused = motion.matches;
  let visible = true;
  let aimX = 0, aimY = 0, turnX = 0, turnY = 0;
  function draw() {
    const mobile = width < 700;
    const size = Math.min(width * (mobile ? .86 : .66), height * .81) / 47;
    ctx.clearRect(0, 0, width, height);
    ctx.save();
    ctx.translate(width * (mobile ? .61 : .62), height * (mobile ? .43 : .46));
    ctx.rotate(-.83 + Math.sin(elapsed * .13) * .23 + turnY);
    const angle = .21 + Math.sin(elapsed * .22) * .55 + turnX;
    const ca = Math.cos(angle), sa = Math.sin(angle);
    const n = Math.floor(elapsed * 85) % paths.length;
    const batch = 80;
    ctx.lineWidth = mobile ? .48 : .74;
    ctx.lineJoin = 'round';
    for (let j = 0; j < paths.length - 1; j += batch) {
      const phase = (paths.length + n - j) % paths.length / paths.length;
      const color = 205 + 119 * (.5 + .5 * Math.cos(phase * 19));
      ctx.strokeStyle = `hsla(${color}, 75%, 44%, ${.18 + .54 * (1 - phase) ** 3})`;
      ctx.beginPath();
      for (let k = j; k <= Math.min(j + batch, paths.length - 1); k++) {
        const [u, v, w] = paths[k];
        const a = (u * ca + v * sa) * size;
        const b = (-w * .91 + (v * ca - u * sa) * .28) * size;
        ctx.lineTo(a, b);
      }
      ctx.stroke();
    }
    const [u, v, w] = paths[n];
    ctx.beginPath();
    ctx.arc((u * ca + v * sa) * size, (-w * .91 + (v * ca - u * sa) * .28) * size, 3, 0, 2 * Math.PI);
    ctx.fillStyle = '#f3693c';
    ctx.fill();
    ctx.restore();
  }
  function resize() {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    if (!width || !height) return;
    ratio = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(2800000 / (width * height)));
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    draw();
  }
  function tick(time) {
    if (time - prev >= 33) {
      elapsed += Math.min(.08, (time - prev) / 1000);
      prev = time;
      turnX += (aimX - turnX) * .065;
      turnY += (aimY - turnY) * .065;
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  function update() {
    cancelAnimationFrame(frame);
    button.textContent = paused ? '播放动画' : '暂停动画';
    if (visible && !paused && !document.hidden && width && height) {
      prev = performance.now();
      frame = requestAnimationFrame(tick);
    }
  }
  button.hidden = false;
  button.addEventListener('click', () => { paused = !paused; update(); });
  canvas.closest('.cover').addEventListener('pointermove', event => {
    aimX = (event.clientX / width - .5) * .75;
    aimY = (event.clientY / height - .5) * .4;
  }, {passive:true});
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; update(); }).observe(canvas);
  }
  motion.addEventListener?.('change', () => { paused = motion.matches; update(); });
  window.addEventListener('resize', () => { resize(); update(); });
  window.addEventListener('hashchange', () => { resize(); update(); });
  document.addEventListener('visibilitychange', update);
  window.addEventListener('pagehide', () => cancelAnimationFrame(frame));
  window.addEventListener('pageshow', update);
  resize();
  update();
})();
