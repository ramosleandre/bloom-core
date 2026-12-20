// Read one showing browser document, never selections retained by inactive tabs.
export function readActiveDocument(window, Atspi, deadline = Date.now() + 1200) {
  const has = (node, state) => node.get_state_set().contains(state);
  const documentRoles = new Set([
    Atspi.Role.DOCUMENT_WEB,
    Atspi.Role.DOCUMENT_TEXT,
    Atspi.Role.DOCUMENT_FRAME,
  ]);
  let visited = 0;
  let incomplete = false;
  const documents = [];
  const limited = (depth) => {
    if (++visited > 500 || depth > 18 || Date.now() > deadline) {
      incomplete = true;
      return true;
    }
    return false;
  };
  function find(node, depth) {
    if (limited(depth)) return;
    try {
      if (documentRoles.has(node.get_role())) {
        if (has(node, Atspi.StateType.SHOWING) && has(node, Atspi.StateType.VISIBLE))
          documents.push(node);
        return; // Hidden tabs and nested frames cannot contribute another document.
      }
      const count = node.get_child_count();
      if (count > 150) incomplete = true;
      for (let i = 0; i < Math.min(count, 150); i++) find(node.get_child_at_index(i), depth + 1);
    } catch {
      incomplete = true;
    }
  }
  const title = window.get_name();
  find(window, 0);
  // An ambiguous split view or changing accessibility tree requires explicit input.
  if (incomplete || documents.length !== 1) return { text: '', source: '' };
  const document = documents[0];
  const name = document.get_name();
  const documentTitle = name.replace(/\s+/gu, ' ').trim();
  const windowTitle = title.replace(/\s+/gu, ' ').trim();
  const browsers = [
    'Mozilla Firefox',
    'Firefox',
    'Firefox Nightly',
    'Firefox Developer Edition',
    'Google Chrome',
    'Chromium',
    'Chrome',
  ];
  // The frame title may update before Firefox finishes publishing its new document.
  if (
    !documentTitle ||
    (windowTitle !== documentTitle &&
      ![' — ', ' - ', ' – '].some((separator) =>
        browsers.some((browser) => windowTitle === documentTitle + separator + browser),
      ))
  )
    return { text: '', source: '' };
  const pieces = [];
  const selections = [];
  let hadSelection = false;
  let unreadableSelection = false;
  let length = 0;
  visited = 0;
  function rangeText(node, text, start, end, depth, selected) {
    if (limited(depth)) return null;
    const value = Atspi.Text.prototype.get_text.call(text, start, end);
    if (!value.includes('\uFFFC')) return value;
    // Firefox exposes inline formatting/links as embedded accessible objects. Resolve
    // their text inside this same document instead of dropping the entire paragraph.
    const hypertext = node.get_hypertext_iface();
    if (!hypertext) return null;
    let offset = start;
    let result = '';
    for (const char of value) {
      if (char !== '\uFFFC') result += char;
      else {
        const index = Atspi.Hypertext.prototype.get_link_index.call(hypertext, offset);
        if (index < 0) return null;
        const link = Atspi.Hypertext.prototype.get_link.call(hypertext, index);
        const child = Atspi.Hyperlink.prototype.get_object.call(link, 0);
        if (
          !child ||
          documentRoles.has(child.get_role()) ||
          child.get_role() === Atspi.Role.PASSWORD_TEXT ||
          !has(child, Atspi.StateType.SHOWING)
        )
          return null;
        const childText = child.get_text_iface();
        if (!childText) return null;
        let from = 0;
        let to = Math.min(Atspi.Text.prototype.get_character_count.call(childText), 48000);
        if (selected && Atspi.Text.prototype.get_n_selections.call(childText) > 0) {
          const selection = Atspi.Text.prototype.get_selection.call(childText, 0);
          from = selection.start_offset;
          to = Math.min(selection.end_offset, from + 48000);
        }
        const expanded = rangeText(child, childText, from, to, depth + 1, selected);
        if (expanded === null) return null;
        result += expanded;
      }
      if (result.length > 48000 || Date.now() > deadline) return null;
      offset++;
    }
    return result;
  }
  function read(node, depth) {
    if (limited(depth)) return;
    try {
      const role = node.get_role();
      const inlineBlock = role === Atspi.Role.PARAGRAPH || role === Atspi.Role.HEADING;
      if (role === Atspi.Role.PASSWORD_TEXT) return;
      if (documentRoles.has(role) && !has(node, Atspi.StateType.SHOWING)) return;
      const text = node.get_text_iface();
      if (text) {
        if (Atspi.Text.prototype.get_n_selections.call(text) > 0) {
          hadSelection = true;
          const selection = Atspi.Text.prototype.get_selection.call(text, 0);
          let value = null;
          try {
            const end = Math.min(selection.end_offset, selection.start_offset + 48000);
            value = Atspi.Text.prototype.get_text.call(text, selection.start_offset, end);
            if (value.includes('\uFFFC'))
              value = inlineBlock
                ? rangeText(node, text, selection.start_offset, end, depth, true)
                : null;
          } catch {
            value = null; /* Fall through to descendants without hypertext. */
          }
          if (value?.trim()) {
            selections.push(value);
            return;
          }
          if (inlineBlock) unreadableSelection = true;
        }
        if (
          documentRoles.has(role) ||
          role === Atspi.Role.PARAGRAPH ||
          has(node, Atspi.StateType.FOCUSED)
        ) {
          let value = null;
          try {
            const end = Math.min(Atspi.Text.prototype.get_character_count.call(text), 16000);
            value = Atspi.Text.prototype.get_text.call(text, 0, end);
            if (value.includes('\uFFFC'))
              value = inlineBlock ? rangeText(node, text, 0, end, depth, false) : null;
          } catch {
            value = null; /* Other descendants may still expose readable text. */
          }
          if (value?.trim() && length < 48000) {
            pieces.push(value);
            length += value.length + 1;
          }
        }
      }
      for (let i = 0; i < Math.min(node.get_child_count(), 150); i++)
        read(node.get_child_at_index(i), depth + 1);
    } catch {
      /* Nodes can disappear; the document identity is checked again below. */
    }
  }
  read(document, 0);
  if (
    unreadableSelection ||
    (hadSelection && !selections.length) ||
    window.get_name() !== title ||
    document.get_name() !== name ||
    !has(document, Atspi.StateType.SHOWING) ||
    !has(document, Atspi.StateType.VISIBLE)
  )
    return { text: '', source: '' };
  return {
    text: [...new Set(selections.length ? selections : pieces)].join('\n').slice(0, 48000),
    source: selections.length ? 'selection' : 'active document',
  };
}
