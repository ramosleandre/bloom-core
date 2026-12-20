// Read only the active application's accessible text, before Bloom shows its overlay.
import Atspi from 'gi://Atspi?version=2.0';
import { readActiveDocument } from './capture-document.mjs';
Atspi.init();
const deadline = Date.now() + 1200;
const has = (node, state) => node.get_state_set().contains(state);
let result = { app: '', title: '', text: '', source: '', url: null };
try {
  const desktop = Atspi.get_desktop(0);
  for (let i = 0; i < desktop.get_child_count(); i++) {
    const app = desktop.get_child_at_index(i);
    for (let j = 0; j < app.get_child_count(); j++) {
      const window = app.get_child_at_index(j);
      if (!has(window, Atspi.StateType.ACTIVE) || !has(window, Atspi.StateType.SHOWING)) continue;
      result.app = app.get_name();
      result.title = window.get_name();
      if (!/firefox|chrom(e|ium)/i.test(result.app)) continue;
      Object.assign(result, readActiveDocument(window, Atspi, deadline));
      if (!has(window, Atspi.StateType.ACTIVE) || window.get_name() !== result.title) {
        result.text = '';
        result.source = '';
      }
      break;
    }
    if (result.text) break;
  }
} catch {
  /* The caller presents an explicit input fallback. */
}
print(JSON.stringify(result));
