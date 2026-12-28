(() => {
  'use strict';

  // 首页装饰场景：独立数学／着色器实现，不加载原型内嵌字体、图标或第三方脚本。
  const scenes = Object.freeze(['fluid', 'aurora', 'contours', 'flow', 'kaleido', 'lorenz', 'koch', 'galaxy']);
  const modes = Object.freeze(['fixed', 'rotate', 'static']);
  const keys = Object.freeze({scene: 'community:home:scene', mode: 'community:home:scene-mode'});
  const defaults = Object.freeze({scene: 'fluid', mode: 'fixed'});
  const labels = Object.freeze({fluid: '流体', aurora: '极光', contours: '等高线', flow: '向量流',
    kaleido: '万花筒', lorenz: '洛伦兹吸引子', koch: '科赫雪花', galaxy: '星系'});
  const pick = (values, value, fallback) => values.includes(value) ? value : fallback;

  function readState(storage) {
    if (!storage || typeof storage.getItem !== 'function') return {...defaults};
    try {
      return {scene: pick(scenes, storage.getItem(keys.scene), defaults.scene),
        mode: pick(modes, storage.getItem(keys.mode), defaults.mode)};
    } catch (_) { return {...defaults}; }
  }

  const prelude = `
precision highp float;
uniform vec2 u_resolution;
uniform float u_time;
const float PI = 3.141592653589793;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1,311.7))) * 43758.5453123); }
vec3 palette(float t, vec3 a, vec3 b, vec3 c) { return mix(a, b, t) + c * t * (1.0-t); }
`;

  // 每个场景拥有独立片元程序；循环次数固定，避免无界 GPU 工作。
  const fragmentShaders = Object.freeze({
    fluid: prelude + `
void main() {
  vec2 p = (2.0*gl_FragCoord.xy-u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  float t = u_time*0.18;
  vec2 q = p;
  for (int i=0;i<4;i++) {
    q += 0.22*vec2(sin(q.y*2.4+t+float(i)), cos(q.x*2.1-t*0.8+float(i)));
  }
  float f = 0.5+0.5*sin(q.x*3.0+sin(q.y*4.0+t));
  vec3 col = palette(f, vec3(0.025,0.09,0.15), vec3(0.04,0.48,0.48), vec3(0.38,0.16,0.09));
  col += 0.09*exp(-5.0*abs(sin(q.x+q.y+t)));
  gl_FragColor = vec4(col,1.0);
}`,
    aurora: prelude + `
void main() {
  vec2 uv = gl_FragCoord.xy/u_resolution.xy;
  vec2 p = (2.0*gl_FragCoord.xy-u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  float t = u_time*0.16;
  vec3 col = mix(vec3(0.015,0.025,0.09), vec3(0.025,0.12,0.16), uv.y);
  for (int i=0;i<3;i++) {
    float fi=float(i);
    float wave = 0.22*sin(p.x*(2.1+fi)+t+fi) + 0.09*sin(p.x*5.0-t*1.4);
    float band = exp(-12.0*abs(p.y-wave+0.2-fi*0.15));
    col += band*mix(vec3(0.05,0.42,0.28),vec3(0.21,0.18,0.52),fi/2.0);
  }
  float star=step(0.997,hash(floor(gl_FragCoord.xy/3.0)));
  col += star*0.4*(0.5+0.5*sin(t*4.0+hash(p)*6.28));
  gl_FragColor=vec4(col,1.0);
}`,
    contours: prelude + `
void main() {
  vec2 p=(2.0*gl_FragCoord.xy-u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  float t=u_time*0.12;
  float h=sin(p.x*2.2+t)+cos(p.y*2.6-t)+0.55*sin(length(p)*5.0-t);
  float levels=abs(fract(h*3.0)-0.5);
  float line=1.0-smoothstep(0.035,0.085,levels);
  float minor=1.0-smoothstep(0.015,0.045,abs(fract(h*12.0)-0.5));
  vec3 col=mix(vec3(0.025,0.075,0.105),vec3(0.055,0.18,0.17),0.5+0.25*h);
  col += line*vec3(0.20,0.68,0.58)+minor*vec3(0.025,0.07,0.06);
  gl_FragColor=vec4(col,1.0);
}`,
    flow: prelude + `
void main() {
  vec2 p=(2.0*gl_FragCoord.xy-u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  float t=u_time*0.2;
  vec2 cell=floor((p+2.0)*14.0);
  vec2 q=fract((p+2.0)*14.0)-0.5;
  float a=sin(cell.x*0.7+t)+cos(cell.y*0.8-t);
  vec2 dir=vec2(cos(a),sin(a));
  float along=dot(q,dir), across=dot(q,vec2(-dir.y,dir.x));
  float streak=exp(-90.0*across*across)*smoothstep(0.46,0.12,abs(along));
  float pulse=0.5+0.5*sin(along*18.0-t*7.0+hash(cell)*6.28);
  vec3 col=vec3(0.025,0.065,0.11)+streak*(0.25+0.75*pulse)*vec3(0.12,0.58,0.64);
  gl_FragColor=vec4(col,1.0);
}`,
    kaleido: prelude + `
void main() {
  vec2 p=(2.0*gl_FragCoord.xy-u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  float t=u_time*0.12;
  float r=length(p), a=atan(p.y,p.x)+t;
  a=abs(mod(a,PI/3.0)-PI/6.0);
  vec2 q=r*vec2(cos(a),sin(a));
  float rings=0.5+0.5*sin(r*16.0-t*3.0+sin(q.x*9.0));
  float petals=0.5+0.5*cos(q.x*12.0-q.y*8.0+t*2.0);
  vec3 col=palette(rings*petals,vec3(0.06,0.025,0.13),vec3(0.38,0.14,0.38),vec3(0.03,0.24,0.22));
  col+=0.16*exp(-3.0*r)*vec3(0.35,0.65,0.62);
  gl_FragColor=vec4(col,1.0);
}`,
    lorenz: prelude + `
uniform sampler2D u_path;
void main() {
  vec2 p=(gl_FragCoord.xy-0.5*u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  float a=0.035*sin(u_time*0.15);
  p=mat2(cos(a),-sin(a),sin(a),cos(a))*p;
  vec2 uv=p*1.12+0.5;
  float trace=texture2D(u_path,uv).r;
  float halo=texture2D(u_path,uv+vec2(0.002,0.0)).r+texture2D(u_path,uv-vec2(0.002,0.0)).r;
  vec3 col=vec3(0.018,0.035,0.075)+trace*vec3(0.22,0.78,0.68)+halo*vec3(0.04,0.13,0.18);
  gl_FragColor=vec4(col,1.0);
}`,
    koch: prelude + `
void main() {
  vec2 p=(2.0*gl_FragCoord.xy-u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  p*=1.25;
  float angle=u_time*0.04;
  p=mat2(cos(angle),-sin(angle),sin(angle),cos(angle))*p;
  float scale=1.0;
  for(int i=0;i<6;i++) {
    p=abs(p);
    if(p.x<p.y) p=p.yx;
    p-=vec2(0.5,0.0);
    p.x=abs(p.x);
    p*=3.0;
    scale*=3.0;
    p-=vec2(1.5,0.0);
  }
  float d=length(p)/scale;
  float line=1.0-smoothstep(0.008,0.025,d);
  float halo=exp(-45.0*d);
  vec3 col=vec3(0.025,0.07,0.12)+line*vec3(0.45,0.78,0.78)+halo*vec3(0.05,0.18,0.22);
  gl_FragColor=vec4(col,1.0);
}`,
    galaxy: prelude + `
void main() {
  vec2 p=(2.0*gl_FragCoord.xy-u_resolution.xy)/min(u_resolution.x,u_resolution.y);
  float t=u_time*0.05;
  float r=length(p), a=atan(p.y,p.x);
  float spiral=0.5+0.5*sin(a*2.0-log(r+0.08)*7.0-t*3.0);
  float disk=exp(-2.8*r)*smoothstep(0.0,0.2,r);
  vec3 col=vec3(0.012,0.018,0.055)+disk*spiral*vec3(0.18,0.25,0.48);
  col+=exp(-8.0*r)*vec3(0.65,0.48,0.28);
  vec2 cell=floor((p+2.0)*80.0);
  vec2 q=fract((p+2.0)*80.0)-0.5;
  float star=step(0.975,hash(cell))*exp(-100.0*dot(q,q));
  col+=star*(0.6+0.4*sin(t*8.0+hash(cell)*PI))*vec3(0.65,0.78,0.9);
  gl_FragColor=vec4(col,1.0);
}`
  });

  function shader(gl, type, source) {
    const item = gl.createShader(type);
    if (!item) throw new Error('无法创建着色器');
    gl.shaderSource(item, source);
    gl.compileShader(item);
    if (!gl.getShaderParameter(item, gl.COMPILE_STATUS)) {
      const message = gl.getShaderInfoLog(item) || '着色器编译失败';
      gl.deleteShader(item);
      throw new Error(message);
    }
    return item;
  }

  function makeLorenzTexture(gl) {
    // 标准参数 sigma=10、rho=28、beta=8/3，RK4 数值积分；仅生成局部轨迹纹理。
    const size = 512;
    const pixels = new Uint8Array(size * size);
    let q = [0.1, 0, 0];
    const dt = 0.005;
    const derivative = v => [10 * (v[1] - v[0]), v[0] * (28 - v[2]) - v[1],
      v[0] * v[1] - (8 / 3) * v[2]];
    const advance = v => {
      const k1 = derivative(v);
      const k2 = derivative(v.map((x, i) => x + k1[i] * dt / 2));
      const k3 = derivative(v.map((x, i) => x + k2[i] * dt / 2));
      const k4 = derivative(v.map((x, i) => x + k3[i] * dt));
      return v.map((x, i) => x + dt * (k1[i] + 2*k2[i] + 2*k3[i] + k4[i]) / 6);
    };
    for (let step = 0; step < 18000; step++) {
      q = advance(q);
      if (step < 1000) continue;
      const x = Math.floor((q[0] / 44 + 0.5) * size);
      const y = Math.floor((1 - q[2] / 52) * size);
      for (let oy = -1; oy <= 1; oy++) for (let ox = -1; ox <= 1; ox++) {
        const px = x + ox, py = y + oy;
        if (px < 0 || px >= size || py < 0 || py >= size) continue;
        const index = py * size + px;
        pixels[index] = Math.min(255, pixels[index] + (ox === 0 && oy === 0 ? 92 : 28));
      }
    }
    const texture = gl.createTexture();
    if (!texture) throw new Error('无法创建洛伦兹轨迹纹理');
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, size, size, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, pixels);
    return texture;
  }

  function createRenderer(canvas, id, win) {
    if (!scenes.includes(id)) throw new Error('未知场景');
    const gl = canvas.getContext && (canvas.getContext('webgl', {alpha: false, antialias: false,
      powerPreference: 'low-power'}) || canvas.getContext('experimental-webgl'));
    if (!gl) throw new Error('WebGL 不可用');
    const vertex = shader(gl, gl.VERTEX_SHADER,
      'attribute vec2 a_position; void main(){gl_Position=vec4(a_position,0.0,1.0);}');
    const fragment = shader(gl, gl.FRAGMENT_SHADER, fragmentShaders[id]);
    const program = gl.createProgram();
    if (!program) throw new Error('无法创建图形程序');
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      const message = gl.getProgramInfoLog(program) || '图形程序链接失败';
      gl.deleteProgram(program);
      throw new Error(message);
    }
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 3,-1, -1,3]), gl.STATIC_DRAW);
    gl.useProgram(program);
    const position = gl.getAttribLocation(program, 'a_position');
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
    const resolution = gl.getUniformLocation(program, 'u_resolution');
    const time = gl.getUniformLocation(program, 'u_time');
    const pathLocation = id === 'lorenz' ? gl.getUniformLocation(program, 'u_path') : null;
    const pathTexture = id === 'lorenz' ? makeLorenzTexture(gl) : null;
    if (pathLocation) gl.uniform1i(pathLocation, 0);
    let disposed = false;
    return {
      resize(width, height, dpr) {
        if (disposed) return;
        const ratio = Math.min(2, Math.max(1, dpr || 1));
        canvas.width = Math.max(1, Math.round(width * ratio));
        canvas.height = Math.max(1, Math.round(height * ratio));
      },
      draw(milliseconds) {
        if (disposed || gl.isContextLost()) return;
        gl.viewport(0, 0, canvas.width, canvas.height);
        gl.uniform2f(resolution, canvas.width, canvas.height);
        gl.uniform1f(time, milliseconds / 1000);
        if (pathTexture) {
          gl.activeTexture(gl.TEXTURE0);
          gl.bindTexture(gl.TEXTURE_2D, pathTexture);
        }
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      },
      dispose() {
        if (disposed) return;
        disposed = true;
        if (pathTexture) gl.deleteTexture(pathTexture);
        gl.deleteBuffer(buffer);
        gl.deleteProgram(program);
      }
    };
  }

  function createController(options) {
    const {doc, win, canvas, controls = {}, media} = options;
    const factories = options.renderers || {};
    const store = options.storage !== undefined ? options.storage : safeStorage(win);
    const rotationMs = options.rotationMs || 8000;
    let state = readState(store);
    let renderer = null;
    let frame = null;
    let generation = 0;
    let started = false;
    let visible = true;
    let lost = false;
    let rotationBase = 0;
    let rotationArmed = false;
    let observer = null;
    const bindings = [];

    function bind(node, name, fn) {
      if (!node || typeof node.addEventListener !== 'function') return;
      node.addEventListener(name, fn);
      bindings.push([node, name, fn]);
    }
    function cancel() {
      if (frame !== null && win && typeof win.cancelAnimationFrame === 'function') win.cancelAnimationFrame(frame);
      frame = null;
    }
    function dispose() {
      generation += 1;
      cancel();
      if (renderer) renderer.dispose();
      renderer = null;
    }
    function reduced() { return Boolean(media && media.matches); }
    function animating() { return state.mode !== 'static' && !reduced(); }
    function canDraw() { return started && visible && !(doc && doc.hidden) && !lost; }
    function fallback(error) {
      dispose();
      canvas.hidden = true;
      canvas.dataset.homeSceneState = 'fallback';
      canvas.dataset.homeSceneError = String(error && error.message || error || 'unknown').slice(0, 240);
      if (controls.status) controls.status.textContent = '动态场景不可用，已保留静态背景。';
      // 故障只报告一次，不建立重试动画环。恢复仅由明确的 contextrestored 或用户切换触发。
      return error;
    }
    function schedule(token) {
      if (!canDraw() || !animating() || frame !== null || token !== generation) return;
      frame = win.requestAnimationFrame(time => tick(token, time));
    }
    function tick(token, time) {
      if (token !== generation || !canDraw()) return;
      frame = null;
      if (!renderer) return;
      try { renderer.draw(time); } catch (error) { fallback(error); return; }
      if (state.mode === 'rotate' && !reduced()) {
        // 首次动画帧只标定起点。若用 0 作基准，页面打开超过间隔后一切换轮换就会立刻跳场景。
        if (!rotationArmed) {
          rotationBase = time;
          rotationArmed = true;
        } else if (time - rotationBase >= rotationMs) {
          state = {...state, scene: scenes[(scenes.indexOf(state.scene) + 1) % scenes.length]};
          rotationBase = time;
          syncControls();
          replace();
          return;
        }
      }
      schedule(token);
    }
    function replace() {
      dispose();
      if (!canDraw()) return;
      const token = generation;
      try {
        const factory = factories[state.scene] || ((target, id) => createRenderer(target, id, win));
        renderer = factory(canvas, state.scene, win);
        renderer.resize(canvas.clientWidth, canvas.clientHeight, win.devicePixelRatio || 1);
        renderer.draw(0);
        canvas.hidden = false;
        canvas.dataset.homeSceneState = animating() ? 'animated' : 'static';
        canvas.dataset.homeSceneCurrent = state.scene;
        delete canvas.dataset.homeSceneError;
        if (controls.status) controls.status.textContent = `当前场景：${labels[state.scene]}。${animating() ? '' : '已按静态偏好停止动画。'}`;
        schedule(token);
      } catch (error) { fallback(error); }
    }
    function syncControls() {
      if (controls.scene) {
        controls.scene.value = state.scene;
        controls.scene.disabled = false;
        controls.scene.setAttribute && controls.scene.setAttribute('aria-label', '数学场景');
      }
      if (controls.mode) {
        controls.mode.value = state.mode;
        controls.mode.disabled = false;
      }
    }
    function persist() {
      let saved = false;
      try {
        if (store && typeof store.setItem === 'function') {
          store.setItem(keys.scene, state.scene);
          store.setItem(keys.mode, state.mode);
          saved = true;
        }
      } catch (_) { saved = false; }
      if (controls.status) controls.status.textContent = saved ? '首页场景偏好已保存到本浏览器。' : '仅在当前页面生效；浏览器存储不可用。';
    }
    function changed() {
      rotationBase = 0;
      rotationArmed = false;
      syncControls();
      replace();
    }
    function onScene() {
      state = {...state, scene: pick(scenes, controls.scene.value, defaults.scene)};
      changed();
      persist();
    }
    function onMode() {
      state = {...state, mode: pick(modes, controls.mode.value, defaults.mode)};
      changed();
      persist();
    }
    function onVisibility() { replace(); }
    function onMotion() { changed(); }
    function onLost(event) {
      if (event && typeof event.preventDefault === 'function') event.preventDefault();
      lost = true;
      fallback(new Error('WebGL context lost'));
    }
    function onRestored() { lost = false; replace(); }
    function onStorage(event) {
      if (event.key !== null && ![keys.scene, keys.mode].includes(event.key)) return;
      state = readState(store);
      changed();
    }
    function onPageHide(event) { if (event.persisted) dispose(); else destroy(); }
    function onPageShow(event) { if (event.persisted && !started) start(); }

    function start() {
      if (started) return;
      started = true;
      state = readState(store);
      syncControls();
      bind(controls.scene, 'change', onScene);
      bind(controls.mode, 'change', onMode);
      bind(doc, 'visibilitychange', onVisibility);
      bind(canvas, 'webglcontextlost', onLost);
      bind(canvas, 'webglcontextrestored', onRestored);
      bind(win, 'storage', onStorage);
      bind(win, 'pagehide', onPageHide);
      bind(win, 'pageshow', onPageShow);
      bind(media, 'change', onMotion);
      const Observer = options.observerFactory || (win && win.IntersectionObserver);
      if (Observer) {
        try {
          observer = options.observerFactory ? Observer(entries => {
            visible = Boolean(entries[0] && entries[0].isIntersecting);
            replace();
          }) : new Observer(entries => {
            visible = Boolean(entries[0] && entries[0].isIntersecting);
            replace();
          }, {rootMargin: '80px'});
          // 观察首层而非可隐藏的画布；故障回退不能把场景永久误判为离屏。
          const observed = typeof canvas.closest === 'function' ? canvas.closest('[data-home-scenes]') || canvas : canvas;
          observer.observe(observed);
        } catch (_) { observer = null; visible = true; }
      }
      replace();
    }
    function destroy() {
      if (!started && !renderer) return;
      started = false;
      dispose();
      if (observer) observer.disconnect();
      observer = null;
      for (const [node, name, fn] of bindings.splice(0)) node.removeEventListener(name, fn);
    }
    return {start, destroy, state: () => ({...state})};
  }

  function safeStorage(win) {
    try { return win && win.localStorage ? win.localStorage : null; } catch (_) { return null; }
  }

  function start(doc, win) {
    const root = doc.querySelector('[data-home-scenes]');
    if (!root) return null;
    const controller = createController({doc, win, canvas: root.querySelector('[data-home-scene-canvas]'),
      controls: {scene: root.querySelector('[data-home-scene]'), mode: root.querySelector('[data-home-scene-mode]'),
        status: root.querySelector('[data-home-scene-status]')},
      media: typeof win.matchMedia === 'function' ? win.matchMedia('(prefers-reduced-motion: reduce)') : null});
    root.homeSceneController = controller;
    controller.start();
    return controller;
  }

  const api = Object.freeze({scenes, modes, keys, defaults, labels, fragmentShaders, readState, createRenderer, createController, start});
  if (typeof module === 'object' && module.exports) module.exports = api;
  else if (typeof document !== 'undefined') {
    const boot = () => start(document, window);
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, {once: true});
    else boot();
  }
})();
