// Sent to the page in an isolated world. No dependencies on Node globals.
export function inspect(spec, op, arg, origin) {
  if (location.origin !== origin) return { error: 'Page changed origin' };
  let root = document, dx = 0, dy = 0;
  const clean = s => (s ?? '').trim().replace(/\s+/g, ' ');
  const labels = el => Array.from(el.labels ?? [], n => clean(n.textContent));
  const name = el => clean(el.getAttribute('aria-label') ||
    el.getAttribute('aria-labelledby')?.split(/\s+/).map(id => root.getElementById(id)?.textContent).join(' ') ||
    labels(el).join(' ') || el.innerText || el.alt || el.value);
  const role = el => el.getAttribute('role') || ({
    BUTTON: 'button', A: 'link', SELECT: 'combobox', TEXTAREA: 'textbox', TABLE: 'table',
    INPUT: ({ checkbox: 'checkbox', radio: 'radio', submit: 'button', button: 'button', search: 'searchbox' })[el.type] || 'textbox'
  })[el.tagName];
  function find({ kind, value, extra }) {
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
      const rect = host.getBoundingClientRect();
      dx += rect.left + host.clientLeft;
      dy += rect.top + host.clientTop;
      root = host.contentDocument;
    } else root = host.shadowRoot;
    if (!root) return { wait: 'open shadow root missing' };
  }
  const matches = find(spec);
  if (op === 'count') return { value: matches.length };
  if (!matches.length) return { wait: 'no match' };
  if (matches.length !== 1) return { error: 'Ambiguous locator (' + matches.length + ' matches)' };
  const el = matches[0];
  const fire = type => el.dispatchEvent(new el.ownerDocument.defaultView.Event(type, { bubbles: true, composed: true }));
  switch (op) {
    case 'text': return { value: el.innerText ?? el.textContent };
    case 'html': return { value: el.outerHTML };
    case 'value': return { value: el.value };
    case 'attribute': return { value: el.getAttribute(arg) };
    case 'checked': return { value: Boolean(el.checked) };
    case 'file': return el.type === 'file' ? el : null;
    case 'rows': {
      if (!el.rows) return { error: 'Expected a table' };
      const matrix = [...el.rows].map(row => [...row.cells].map(c => c.innerText.trim()));
      if (!matrix.length) return { value: [] };
      const headings = [...el.rows[0].cells].some(c => c.tagName === 'TH') ?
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
      if (!el.options || ![...el.options].some(o => o.value === arg && !o.disabled))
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
  if (op === 'point') {
    if (el.matches(':disabled,[aria-disabled=true]')) return { wait: 'disabled' };
    if (!el.contains(root.elementFromPoint(cx, cy))) return { wait: 'covered' };
  }
  return { value: { x: cx + dx, y: cy + dy, left: dx + rect.left + scrollX, top: dy + rect.top + scrollY,
    width: rect.width, height: rect.height } };
}
