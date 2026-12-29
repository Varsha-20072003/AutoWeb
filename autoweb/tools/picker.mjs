// Runs in the selected document's isolated world.
export function pick(timeout) {
  return new Promise(resolve => {
    const box = document.createElement('div');
    box.style.cssText = 'pointer-events:none;position:fixed;z-index:2147483647;outline:2px solid #148eab;background:#148eab20';
    const badge = document.createElement('span');
    badge.style.cssText = 'position:absolute;top:100%;left:0;background:#063449;color:white;padding:5px;font:13px monospace;white-space:nowrap';
    box.append(badge);
    document.documentElement.append(box);
    const controller = new AbortController();
    const options = { capture: true, signal: controller.signal };
    const timer = setTimeout(() => finish(null), timeout);
    function finish(result) {
      clearTimeout(timer);
      controller.abort();
      box.remove();
      resolve(result);
    }
    function candidates(el) {
      const list = [];
      function add(css) {
        if (document.querySelectorAll(css).length !== 1 || document.querySelector(css) !== el) return;
        const expr = 'page.locator(' + JSON.stringify(css) + ')';
        list.push({ css, javascript: expr, python: expr });
      }
      const generated = /\d{4,}|[a-f\d]{8,}/i.test(el.id);
      if (el.id && !generated) add('#' + CSS.escape(el.id));
      for (const attr of ['data-testid', 'aria-label', 'name', 'placeholder']) {
        if (el.getAttribute(attr)) add(el.localName + '[' + attr + '=' + CSS.escape(el.getAttribute(attr)) + ']');
      }
      if (generated) add('#' + CSS.escape(el.id));
      if (!list.length) {
        let path = '';
        for (let n = el; n?.parentElement; n = n.parentElement) {
          const index = [...n.parentElement.children].indexOf(n) + 1;
          path = n.localName + ':nth-child(' + index + ')' + (path && ' > ' + path);
          add(path);
          if (list.length) break;
        }
      }
      return list;
    }
    window.addEventListener('pointermove', event => {
      const { x, y, width, height } = event.target.getBoundingClientRect();
      Object.assign(box.style, { left: x + 'px', top: y + 'px', width: width + 'px', height: height + 'px' });
      badge.textContent = candidates(event.target)[0]?.css || 'Choose another element';
    }, options);
    window.addEventListener('click', event => {
      event.preventDefault();
      event.stopImmediatePropagation();
      finish(candidates(event.target));
    }, options);
    window.addEventListener('keydown', e => { if (e.key === 'Escape') finish(null); }, options);
  });
}
