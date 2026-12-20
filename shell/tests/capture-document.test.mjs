import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readActiveDocument } from '../../src/bloom/surface/scripts/capture-document.mjs';

const Role = {
  DOCUMENT_WEB: 1,
  DOCUMENT_TEXT: 2,
  DOCUMENT_FRAME: 3,
  PARAGRAPH: 4,
  PASSWORD_TEXT: 5,
  FRAME: 6,
};
const StateType = { SHOWING: 1, VISIBLE: 2, FOCUSED: 3 };
class Text {
  get_n_selections() {
    return this.selected ? 1 : 0;
  }
  get_selection() {
    return this.range ?? { start_offset: 0, end_offset: this.value.length };
  }
  get_character_count() {
    return this.value.length;
  }
  get_text(start, end) {
    this.onRead?.();
    return this.value.slice(start, end);
  }
}
class Node extends Text {
  constructor(role, name, { value = '', selected = false, showing = true, children = [] } = {}) {
    super();
    Object.assign(this, { role, name, value, selected, showing, children });
  }
  get_role() {
    return this.role;
  }
  get_name() {
    return this.name;
  }
  get_state_set() {
    return {
      contains: (state) =>
        state === StateType.VISIBLE || (state === StateType.SHOWING && this.showing),
    };
  }
  get_text_iface() {
    return this.value ? this : null;
  }
  get_child_count() {
    return this.children.length;
  }
  get_child_at_index(i) {
    return this.children[i];
  }
}
const Atspi = { Role, StateType, Text };
const page = (name, options) => new Node(Role.DOCUMENT_WEB, name, options);
const window = (...children) => new Node(Role.FRAME, 'Deadlock fixture — Firefox', { children });

for (const oldFirst of [true, false]) {
  test(`only the showing tab's selection is captured (old tab first=${oldFirst})`, () => {
    const old = page('Korean lesson', {
      value: 'Korean vocabulary',
      selected: true,
      showing: false,
    });
    const current = page('Deadlock fixture', {
      value: 'Deadlock article selection.',
      selected: true,
    });
    const result = readActiveDocument(
      window(...(oldFirst ? [old, current] : [current, old])),
      Atspi,
    );
    assert.deepEqual(result, { text: 'Deadlock article selection.', source: 'selection' });
  });
}
test('an old tab selection cannot override the current document with no selection', () => {
  const old = page('Korean lesson', { value: 'Korean vocabulary', selected: true, showing: false });
  const current = page('Deadlock fixture', { value: 'Deadlock article content.' });
  assert.deepEqual(readActiveDocument(window(old, current), Atspi), {
    text: 'Deadlock article content.',
    source: 'active document',
  });
});
test('hidden nested documents cannot contribute retained selections', () => {
  const current = page('Deadlock fixture', {
    children: [
      new Node(Role.PARAGRAPH, '', { value: 'Current paragraph.' }),
      page('Hidden frame', { value: 'Hidden selection', selected: true, showing: false }),
    ],
  });
  assert.equal(readActiveDocument(window(current), Atspi).text, 'Current paragraph.');
});
test('ambiguous or absent showing documents require explicit context', () => {
  assert.equal(readActiveDocument(window(page('One'), page('Two')), Atspi).text, '');
  assert.equal(readActiveDocument(window(page('Hidden', { showing: false })), Atspi).text, '');
});
test('a stale showing document cannot be paired with another tab title', () => {
  const stale = page('Korean lesson', { value: 'Korean vocabulary', selected: true });
  assert.equal(readActiveDocument(window(stale), Atspi).text, '');
});
test('a shared title prefix does not establish document identity', () => {
  const old = page('Deadlock fixture', { value: 'Old article.', selected: true });
  const root = window(old);
  root.name = 'Deadlock fixture - Another article — Firefox';
  assert.equal(readActiveDocument(root, Atspi).text, '');
});
test('a document without a usable identity requires explicit context', () => {
  assert.equal(
    readActiveDocument(window(page('', { value: 'Unidentified text.' })), Atspi).text,
    '',
  );
});
test('a tab switch during extraction discards the snapshot', () => {
  const current = page('Deadlock fixture', { value: 'Current selection.', selected: true });
  const root = window(current);
  current.onRead = () => {
    root.name = 'Korean lesson — Firefox';
  };
  assert.equal(readActiveDocument(root, Atspi).text, '');
  current.onRead = () => {
    current.showing = false;
  };
  assert.equal(readActiveDocument(root, Atspi).text, '');
});
test('multi-paragraph selections survive embedded-object placeholders', () => {
  const current = page('Deadlock fixture', {
    value: '\uFFFC\uFFFC',
    selected: true,
    children: [
      new Node(Role.PARAGRAPH, '', { value: 'First selected paragraph.', selected: true }),
      new Node(Role.PARAGRAPH, '', { value: 'Second selected paragraph.', selected: true }),
      new Node(Role.PASSWORD_TEXT, '', { value: 'Private input', selected: true }),
    ],
  });
  assert.equal(
    readActiveDocument(window(current), Atspi).text,
    'First selected paragraph.\nSecond selected paragraph.',
  );
});
test('expired traversal never falls back to arbitrary tab text', () => {
  assert.equal(readActiveDocument(window(page('Deadlock', { value: 'Text.' })), Atspi, 0).text, '');
});

class Hyperlink {
  constructor(node) {
    this.node = node;
  }
  get_object() {
    return this.node;
  }
}
class Hypertext {
  constructor(links) {
    this.links = links;
  }
  get_link_index(offset) {
    return this.links.findIndex((link) => link.offset === offset);
  }
  get_link(index) {
    return new Hyperlink(this.links[index].node);
  }
}
const richAtspi = { ...Atspi, Hypertext, Hyperlink };
function richParagraph(selected = true) {
  const bold = new Node(10, '', { value: 'formatted text', selected });
  const link = new Node(11, '', { value: 'linked text', selected });
  const paragraph = new Node(Role.PARAGRAPH, '', {
    value: 'Some \uFFFC and \uFFFC.',
    selected,
    children: [bold, link],
  });
  paragraph.get_hypertext_iface = () =>
    new Hypertext([
      { offset: 5, node: bold },
      { offset: 11, node: link },
    ]);
  return { paragraph, bold, link };
}
test('selected inline formatting and links retain the whole passage', () => {
  const { paragraph } = richParagraph();
  const root = window(
    page('Deadlock fixture', { value: '\uFFFC', selected: true, children: [paragraph] }),
  );
  assert.deepEqual(readActiveDocument(root, richAtspi), {
    text: 'Some formatted text and linked text.',
    source: 'selection',
  });
});
test('partial selection inside inline text preserves its range', () => {
  const { paragraph, bold } = richParagraph();
  paragraph.range = { start_offset: 5, end_offset: 6 };
  bold.range = { start_offset: 0, end_offset: 9 };
  assert.equal(
    readActiveDocument(window(page('Deadlock fixture', { children: [paragraph] })), richAtspi).text,
    'formatted',
  );
});
test('unselected rich paragraphs remain readable without repeated container text', () => {
  const { paragraph } = richParagraph(false);
  const root = window(page('Deadlock fixture', { value: '\uFFFC', children: [paragraph] }));
  assert.equal(readActiveDocument(root, richAtspi).text, 'Some formatted text and linked text.');
});
test('unreadable selections do not silently fall back to a different paragraph', () => {
  const selected = new Node(Role.PARAGRAPH, '', { value: 'Selected \uFFFC.', selected: true });
  const other = new Node(Role.PARAGRAPH, '', { value: 'Unrelated unselected paragraph.' });
  assert.equal(
    readActiveDocument(window(page('Deadlock fixture', { children: [selected, other] })), Atspi)
      .text,
    '',
  );
});
test('embedded hidden documents and passwords cannot supply selected text', () => {
  for (const protectedNode of [
    page('Hidden lesson', { value: 'Hidden source', selected: true, showing: false }),
    new Node(Role.PASSWORD_TEXT, '', { value: 'Password', selected: true }),
  ]) {
    const paragraph = new Node(Role.PARAGRAPH, '', { value: '\uFFFC', selected: true });
    paragraph.get_hypertext_iface = () => new Hypertext([{ offset: 0, node: protectedNode }]);
    assert.equal(
      readActiveDocument(window(page('Deadlock fixture', { children: [paragraph] })), richAtspi)
        .text,
      '',
    );
  }
});
