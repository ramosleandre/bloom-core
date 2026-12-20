/* Captures only in response to a native Bloom request while this browser is focused. */
const api = globalThis.browser ?? globalThis.chrome;
let port;
let connectionError = '';
function connect() {
  if (port) return;
  port = api.runtime.connectNative('com.bloom.capture');
  port.onDisconnect.addListener(() => {
    connectionError = api.runtime.lastError?.message ?? 'Bloom capture disconnected';
    api.action.setBadgeText({ text: '!' });
    api.action.setTitle({ title: connectionError + '. Click to reconnect.' });
    port = null;
  });
  port.onMessage.addListener(async (request) => {
    if (request.type !== 'capture') return;
    api.action.setBadgeText({ text: '' });
    const reply = (value) => port?.postMessage({ ...value, request_id: request.request_id });
    try {
      const window = await api.windows.getLastFocused();
      if (!window.focused || window.type !== 'normal') {
        reply({ focused: false });
        return;
      }
      const [tab] = await api.tabs.query({ active: true, windowId: window.id });
      if (!tab?.id || !/^https?:\/\//.test(tab.url ?? '')) {
        reply({ focused: false });
        return;
      }
      const [result] = await api.scripting.executeScript({
        target: { tabId: tab.id },
        func: () => {
          const selected = globalThis.getSelection()?.toString().trim() ?? '';
          // Avoid hidden text and unrelated sidebars; mail-specific bodies precede generic content.
          const bodies = [
            ...document.querySelectorAll('[role="main"] .a3s, [role="main"] [role="document"]'),
          ].filter((node) => node.getClientRects().length && node.innerText?.trim());
          const target = bodies.at(-1) ?? document.querySelector('article, main, [role="main"]');
          const fallback = [...document.querySelectorAll('p, h1, h2, h3, li, pre')]
            .filter(
              (node) => node.getClientRects().length && !node.closest('nav, aside, header, footer'),
            )
            .map((node) => node.innerText)
            .join('\n');
          const text = selected || target?.innerText || fallback;
          return {
            text: text.slice(0, 48000),
            source: selected ? 'Browser selection' : 'Browser main content',
            title: document.title.slice(0, 500),
            url: location.href.slice(0, 2000),
          };
        },
      });
      reply({ ...result.result, app: 'browser', focused: true });
    } catch (error) {
      reply({ focused: false, error: String(error) });
    }
  });
}
connect();
api.runtime.onStartup.addListener(connect);
api.runtime.onInstalled.addListener(connect);
// Opening the extension is a recovery action if the native host was installed afterward.
api.action.onClicked.addListener(() => {
  if (!port) connect();
});
