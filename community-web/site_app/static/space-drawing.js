// Keep live strokes, saved history and exports on the same renderer.
window.MathesisBoard = (() => {
  const colors = {ink:'#1f2940', blue:'#255ac4', green:'#087a63', red:'#c24035'};
  function math(el, text) {
    try {
      window.katex.render(text, el, {trust:false, strict:'ignore', maxExpand:250, maxSize:5, throwOnError:true});
      return true;
    } catch {
      el.textContent = text;
      return false;
    }
  }

  function element(tag, attrs) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.entries(attrs).forEach(([name,value]) => el.setAttribute(name, String(value)));
    return el;
  }
  function strokePath(points) {
    const [x, y] = points[0];
    let path = 'M' + x + ' ' + y;
    for (let i = 1; i < points.length - 1; i++) {
      const [u,v] = points[i], [a,b] = points[i+1];
      path += ' Q' + u + ' ' + v + ' ' + (u+a)/2 + ' ' + (v+b)/2;
    }
    return path + ' L' + points[points.length-1].join(' ');
  }
  function render(mark) {
    const [x,y] = mark.points[0];
    const [endX,endY] = mark.points[mark.points.length-1];
    const ink = colors[mark.color];
    const g = element('g', {});
    if (mark.id) {
      g.dataset.mark = mark.id;
      g.dataset.mine = mark.mine;
      g.dataset.erasable = mark.erasable;
    }
    if (mark.tool === 'math' || mark.tool === 'text') {
      const width = 510;
      const box = element('foreignObject', {x:Math.min(x,1070), y:Math.min(y,690), width, height:150});
      const label = document.createElement('span');
      label.className = 'wk-annotation';
      label.style.color = ink;
      if (mark.tool === 'math') math(label, mark.text);
      else label.textContent = mark.text;
      box.append(label);
      g.append(box);
    } else {
      const common = {stroke:ink, fill:'none', 'stroke-width':mark.width || 4, 'stroke-linecap':'round','stroke-linejoin':'round'};
      const shape = mark.tool === 'oval' ?
        element('ellipse', {...common,cx:(x+endX)/2,cy:(y+endY)/2,rx:Math.abs(x-endX)/2,ry:Math.abs(y-endY)/2}) :
        element('path', {...common, d:strokePath(mark.points)});
      const hit = shape.cloneNode();
      hit.setAttribute('stroke-width', 18);
      hit.setAttribute('stroke', 'transparent');
      g.append(hit,shape);
    }
    return g;
  }
  function fitLabel(g) {
    const box = g.querySelector('foreignObject');
    if (!box) return;
    const label = box.firstElementChild;
    const width = Math.min(1150, Math.max(15, label.scrollWidth + 8));
    const height = Math.min(735, Math.max(35, label.scrollHeight + 4));
    box.setAttribute('width', width);
    box.setAttribute('height', height);
    box.setAttribute('x', Math.min(Number(box.getAttribute('x')),1200-width));
    box.setAttribute('y', Math.min(Number(box.getAttribute('y')),750-height));
  }
  return {colors, math, element, render, fitLabel};
})();
