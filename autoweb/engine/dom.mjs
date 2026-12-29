// Sent to the page in an isolated world. No dependencies on Node globals.
export function inspect(spec, op, arg, origin) {
  if (location.origin !== origin) return { error: 'Page changed origin' };
  let root = document, dx = 0, dy = 0;
  const ancestors = [];
  const pointing = op === 'point' || op === 'confirm';
  const clean = s => (s ?? '').trim().replace(/\s+/g, ' ');
  const labels = el => Array.from(el.labels ?? [], n => clean(n.textContent));
  const name = el => clean(el.getAttribute('aria-label') ||
    el.getAttribute('aria-labelledby')?.split(/\s+/).map(id => root.getElementById(id)?.textContent).join(' ') ||
    labels(el).join(' ') || el.innerText || el.alt || el.value);
  const role = el => el.getAttribute('role') || ({
    BUTTON: 'button', A: 'link', SELECT: 'combobox', TEXTAREA: 'textbox', TABLE: 'table',
    INPUT: ({ checkbox: 'checkbox', radio: 'radio', submit: 'button', button: 'button', search: 'searchbox' })[el.type] || 'textbox'
  })[el.tagName];
  // Rank semantic names above implementation details. Never act on partial matches.
  function rank(query) {
    const normalize = text => clean(text).normalize('NFKC')
      .replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().replace(/[\s_-]+/g, ' ').trim();
    const target = normalize(query);
    if (!target) return [];
    const words = new Set(target.split(' '));
    const result = [];
    const controls = root.querySelectorAll('input,textarea,select,button,a[href],[role],[contenteditable=true],[data-testid]');
    for (const el of controls) {
      if (el.type === 'password' || el.closest('[inert],[aria-hidden=true]') ||
          !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
      const group = el.closest('fieldset,section,[role=group]');
      const context = group?.getAttribute('aria-label') || group?.querySelector('legend,h2,h3')?.innerText;
      const phrases = [
        [el.getAttribute('aria-label'),100], [el.getAttribute('aria-labelledby')?.split(/\s+/)
          .map(id=>root.getElementById(id)?.textContent).join(' '),100],
        ...labels(el).map(label=>[label,100]),
        [el.matches('button,a,[role=button],[role=link]') ? el.innerText : '',100],
        [el.matches('input[type=submit],input[type=button]') ? el.value : '',100],
        [el.getAttribute('placeholder'),96], [el.title,95], [el.getAttribute('data-testid'),94],
        [el.getAttribute('name'),93], [el.id,92]
      ];
      let score = 0;
      for (const [text, weight] of phrases) {
        const phrase = normalize(text);
        if (!phrase) continue;
        if (target === phrase) score = Math.max(score, weight);
        if (context && normalize(context + ' ' + phrase) === target) score = Math.max(score, 98);
        const tokens = new Set(phrase.split(' '));
        const common = [...words].filter(w=>tokens.has(w)).length;
        const partial = phrase.includes(target) || target.includes(phrase);
        score = Math.max(score, Math.round(85 * 2 * common / (words.size + tokens.size)), partial ? 45 : 0);
      }
      if (score) result.push({ el, score });
    }
    return result.sort((a,b)=>b.score-a.score);
  }
  function suggestion({el,score}) {
    for (const attr of ['data-testid','aria-label','name','placeholder','id']) {
      const value = el.getAttribute(attr);
      if (!value) continue;
      const css = el.localName + '[' + attr + '=' + CSS.escape(value) + ']';
      if (root.querySelectorAll(css).length === 1) return {css, score};
    }
    let css = '';
    for (let n=el; n?.parentElement; n=n.parentElement) {
      css = n.localName + ':nth-child(' + ([...n.parentElement.children].indexOf(n)+1) + ')' + (css && ' > ' + css);
      if (root.querySelectorAll(css).length === 1) return {css, score};
    }
    return null;
  }
  function find({ kind, value, extra }) {
    if (kind === 'smart') return rank(value).filter(r=>r.score>=90).map(r=>r.el);
    if (kind === 'css') return [...root.querySelectorAll(value)];
    if (kind === 'xpath') {
      const nodes = (root.ownerDocument || root).evaluate(value, root, null, 7);
      return Array.from({ length: nodes.snapshotLength }, (_, i) => nodes.snapshotItem(i)).filter(n => n.nodeType === 1);
    }
    const matches = [...root.querySelectorAll('*')].filter(el => {
      switch (kind) {
        case 'role': return role(el) === value && (extra == null || name(el) === extra);
        case 'label': return labels(el).includes(value) || el.getAttribute('aria-label') === value;
        case 'placeholder': return el.getAttribute('placeholder') === value;
        case 'testId': return el.getAttribute('data-testid') === value;
        case 'attr': return el.getAttribute(value) === extra;
        case 'text': return clean(el.innerText) === value;
        default: throw Error('Unknown locator');
      }
    });
    return kind === 'text' ? matches.filter(el => !matches.some(other => other !== el && el.contains(other))) : matches;
  }
  for (const scope of spec.scopes) {
    const hosts = find({ kind: 'css', value: scope.selector });
    if (!hosts.length) return { wait: 'scope missing' };
    if (hosts.length !== 1) return { error: 'Ambiguous scope' };
    const host = hosts[0];
    if (scope.kind === 'frame') {
      if (!host.contentDocument) return { error: 'Expected an accessible same-origin frame' };
      if (op === 'point') host.scrollIntoView({ block: 'nearest', behavior: 'instant' });
      if (pointing) {
        for (let n=host; n; n=n.parentElement) {
          const style=n.ownerDocument.defaultView.getComputedStyle(n);
          if (style.transform !== 'none' || style.scale && style.scale !== 'none' ||
              style.rotate && style.rotate !== 'none' || parseFloat(style.zoom || 1) !== 1)
            return {error:'Transformed frames require manual interaction'};
        }
      }
      const rect = host.getBoundingClientRect();
      dx += rect.left + host.clientLeft;
      dy += rect.top + host.clientTop;
      ancestors.push({root,host,dx:rect.left+host.clientLeft,dy:rect.top+host.clientTop});
      root = host.contentDocument;
    } else {
      ancestors.push({root,host,dx:0,dy:0});
      root = host.shadowRoot;
    }
    if (!root) return { wait: 'open shadow root missing' };
  }
  if (op === 'suggest') return { value: rank(spec.value).slice(0, 5).map(suggestion).filter(Boolean) };
  const matches = find(spec);
  if (op === 'count') return { value: matches.length };
  if (op === 'canAdvance' && !matches.length) return { value: false };
  if (!matches.length) return { wait: 'no match' };
  if (matches.length !== 1) return { error: 'Ambiguous locator (' + matches.length + ' matches)' };
  const el = matches[0];
  const visible = node => node.checkVisibility({visibilityProperty:true,opacityProperty:true});
  const disabled = () => el.matches(':disabled') || el.closest('[aria-disabled=true i],[inert]') ||
    ancestors.some(({host})=>host.closest('[aria-disabled=true i],[inert]'));
  if (op === 'canAdvance') return { value: visible(el) && !el.hasAttribute('disabled') && !disabled() };
  if ((pointing || ['file','select','focus','focused'].includes(op)) && disabled()) return {wait:'disabled'};
  const fire = type => el.dispatchEvent(new el.ownerDocument.defaultView.Event(type, { bubbles: true, composed: true }));
  switch (op) {
    case 'text': return { value: el.innerText ?? el.textContent };
    case 'html': return { value: el.outerHTML };
    case 'value': return { value: el.isContentEditable ? el.innerText : el.value };
    case 'focused': return {value:el.getRootNode().activeElement === el};
    case 'toggle':
      if (!el.matches('input[type=checkbox],input[type=radio]')) return {error:'Expected a checkbox or radio button'};
      return {value:el.checked};
    case 'attribute': return { value: el.getAttribute(arg) };
    case 'checked': return { value: Boolean(el.checked) };
    case 'file': return el.type === 'file' ? el : null;
    case 'rows': {
      if (!el.rows) return { error: 'Expected a table' };
      if (el.closest('[aria-busy=true i]')) return {wait:'table loading'};
      const rows = [...el.rows].filter(visible);
      const matrix = rows.map(row => [...row.cells].map(c => c.innerText.trim()));
      if (!matrix.length) return { value: [] };
      const headings = [...rows[0].cells].some(c => c.tagName === 'TH') ?
        matrix.shift() : matrix[0].map((_, i) => 'column' + (i + 1));
      if (new Set(headings).size !== headings.length || matrix.some(r => r.length !== headings.length))
        return { error: 'Expected unique headers and a rectangular table' };
      return { value: matrix.map(row => Object.fromEntries(headings.map((h, i) => [h, row[i]]))) };
    }
    case 'focus':
      if (arg && (el.readOnly || !(el.isContentEditable || ['INPUT', 'TEXTAREA'].includes(el.tagName))))
        return { error: 'Expected an editable field' };
      el.focus();
      if (el.getRootNode().activeElement !== el) return { error: 'Cannot focus this element' };
      if (arg === 'replace') {
        if (typeof el.select === 'function') el.select();
        else el.ownerDocument.getSelection().selectAllChildren(el);
      }
      return { value: true };
    case 'select':
      const options=el.options && [...el.options].filter(o=>o.value===arg);
      if (options?.length!==1 || options[0].matches(':disabled') || options[0].closest('[aria-disabled=true i],[inert]'))
        return { error: 'Expected a selectable option value' };
      el.value = arg;
      fire('input');
      fire('change');
      return { value: true };
    case 'scroll':
      el.scrollIntoView({ block: 'center', behavior: 'instant' });
      return { value: true };
  }
  if (op === 'point') el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
  const rect = el.getBoundingClientRect();
  const style = el.ownerDocument.defaultView.getComputedStyle(el);
  if (!rect.width || !rect.height || style.visibility !== 'visible' || Number(style.opacity) === 0)
    return { wait: 'not visible' };
  const cx = rect.left + rect.width / 2, cy = rect.top + rect.height / 2;
  if (pointing) {
    if (!el.contains(root.elementFromPoint(cx, cy))) return { wait: 'covered' };
    let x=cx, y=cy;
    for (const parent of ancestors.reverse()) {
      x+=parent.dx;
      y+=parent.dy;
      if (parent.root.elementFromPoint(x,y) !== parent.host) return {wait:'covered ancestor'};
    }
  }
  const ids = globalThis.__autoWebElements ??= new WeakMap();
  if (!ids.has(el)) ids.set(el,performance.timeOrigin+'-'+performance.now()+'-'+Math.random());
  return { value: { node:ids.get(el), x: cx + dx, y: cy + dy, left: dx + rect.left + scrollX, top: dy + rect.top + scrollY,
    width: rect.width, height: rect.height } };
}
