// Sense source for web browsers: id `ext.browser`, channel `app_extension`, through `sense-nmh`.
// Specification: sense/spec/extensions.md (`ext.browser`) and sense/spec/02-sources.md.
//
// Rules this file keeps:
// - it reads only when the Sense service asks (on-request level: no background reading), and
//   only the active tab of the browser window that has the input focus;
// - requests are a closed set (`source.read`); nothing received is ever evaluated, and page text
//   is sent as data;
// - only http, https and file pages are read; private windows report `private: true` and nothing
//   else; the page's `desktop-context` hint is obeyed; secure fields are described, never read;
// - it stores nothing, and stays quiet when the service is absent.

const api = globalThis.browser ?? globalThis.chrome;
const HOST = 'local.bloom.sense';
const RETRY_MS = [1000, 5000, 30000, 60000];
const READABLE = /^(https?|file):/;
const KNOWN_SIGNALS = new Set(['browser', 'document', 'selection', 'focus.element']);

let port = null;
let attempt = 0;
let timer = null;

function connect() {
    if (port || timer) return;
    try {
        port = api.runtime.connectNative(HOST);
    } catch (_) {
        port = null;
        retry();
        return;
    }
    port.onMessage.addListener(onMessage);
    port.onDisconnect.addListener(() => {
        port = null;     // the bridge is not installed, or ended: try again later, silently
        retry();
    });
}

function retry() {
    if (timer) return;
    const delay = RETRY_MS[Math.min(attempt++, RETRY_MS.length - 1)];
    timer = setTimeout(() => {
        timer = null;
        connect();
    }, delay);
}

async function onMessage(message) {
    if (message?.method === 'source.welcome') {
        attempt = 0;
        return;
    }
    if (message?.method !== 'source.read') return;
    const {request_id: requestId, signals, deadline_ms: deadlineMs} = message.params ?? {};
    if (!Number.isSafeInteger(requestId) || !Array.isArray(signals)) return;
    const asked = new Set(signals.filter((s) => KNOWN_SIGNALS.has(s)));
    const budget = Math.max(10, Math.min(Number(deadlineMs) || 50, 5000) - 5);
    let patches = [];
    try {
        patches = await read(asked, budget);
    } catch (_) {
        patches = [];
    }
    port?.postMessage({jsonrpc: '2.0', method: 'source.result', params: {request_id: requestId, patches}});
}

// ── Reading the focused tab ───────────────────────────────────────────────────────────────

async function read(asked, budget) {
    const started = Date.now();
    const win = await api.windows.getLastFocused({windowTypes: ['normal']});
    if (!win) return [];
    if (!win.focused) {
        // None of this browser's windows has the input focus: another application, or another
        // browser, is in front. Nothing to say.
        return [];
    }
    const [tab] = await api.tabs.query({active: true, windowId: win.id});
    if (!tab) return [];
    const facts = {
        type: 'browser_tab',
        window: String(win.id),
        tab: String(tab.id),
        focused: true,
        private: Boolean(win.incognito || tab.incognito),
        audible: Boolean(tab.audible),
    };
    // A private window: the fact only. The URL is only visible to the extension on pages it may
    // read (host permissions), so a missing URL also means "not a page we read".
    if (facts.private || !READABLE.test(tab.url ?? '')) return [facts];

    const wantSelection = asked.has('selection');
    const wantElement = asked.has('focus.element');
    const wantDocument = asked.has('document') || asked.has('browser');
    const page = await withDeadline(readTab(tab.id, wantSelection, wantElement), budget - (Date.now() - started));
    if (page === TIMED_OUT) {
        // The page did not answer in time, so its hint is unknown: report nothing from it.
        return [facts];
    }
    if (page?.context) facts.context = page.context;
    if (facts.context === 'none') return [facts];
    if (wantDocument) {
        facts.url = tab.url;
        if (tab.title) facts.title = tab.title;
    }
    // `page` is null when the browser does not let extensions script this page (its own
    // pages, the extension store): URL and title only.
    if (!page || facts.context === 'metadata') return [facts];
    if (wantElement && page.element) facts.element = page.element;
    if (wantSelection && typeof page.selection === 'string') facts.selection = page.selection;
    return [facts];
}

const TIMED_OUT = Symbol('timed out');

function withDeadline(promise, ms) {
    return new Promise((resolve) => {
        const t = setTimeout(() => resolve(TIMED_OUT), Math.max(0, ms));
        promise.then((v) => {
            clearTimeout(t);
            resolve(v);
        }, () => {
            clearTimeout(t);
            resolve(null);
        });
    });
}

async function readTab(tabId, wantSelection, wantElement) {
    const results = await api.scripting.executeScript({
        target: {tabId, allFrames: true},
        func: readFrame,
        args: [wantSelection, wantElement],
    });
    const frames = results.map((r) => ({frameId: r.frameId, ...(r.result ?? {})}));
    const top = frames.find((f) => f.frameId === 0);
    if (!top) return null;
    // The frame the user is typing or selecting in: it has the focus and its focused element is
    // not itself a frame. Otherwise the top document.
    const focused = frames.find((f) => f.focused && f.leaf) ?? top;
    const hints = [top.context, focused.context];
    const context = hints.includes('none') ? 'none' : hints.includes('metadata') ? 'metadata' : null;
    return {context, selection: focused.selection, element: focused.element};
}

// Runs inside the page (the extension's isolated world), once per frame. It must be
// self-contained: it is serialized and injected. It returns plain data and never reads the
// value of a secure field.
function readFrame(wantSelection, wantElement) {
    const MAX_TEXT = 1000000;
    const MAX_LABEL = 200;
    const SECRET_AUTOCOMPLETE = /\b(current-password|new-password|one-time-code|cc-number|cc-csc|cc-exp(-month|-year)?)\b/;
    const TEXT_INPUTS = new Set(['', 'text', 'search', 'email', 'url', 'tel', 'number']);

    const meta = document.querySelector('meta[name="desktop-context" i]');
    const hint = (meta?.getAttribute('content') ?? '').trim().toLowerCase();
    const context = hint === 'none' ? 'none' : hint === 'metadata' ? 'metadata' : null;

    let el = document.activeElement;
    while (el?.shadowRoot?.activeElement) el = el.shadowRoot.activeElement;
    const tag = el?.tagName?.toLowerCase() ?? '';
    const type = tag === 'input' ? (el.getAttribute('type') ?? '').toLowerCase() : '';
    const autocomplete = (el?.getAttribute?.('autocomplete') ?? '').toLowerCase();
    const secure = type === 'password' || SECRET_AUTOCOMPLETE.test(autocomplete);
    const textInput = tag === 'input' && TEXT_INPUTS.has(type);
    const out = {
        focused: document.hasFocus(),
        leaf: tag !== 'iframe' && tag !== 'frame',
        context,
    };
    if (context) return out;

    if (wantElement && el) {
        let role = 'unknown';
        if (secure) role = 'secure_text_field';
        else if (textInput) role = 'text_field';
        else if (tag === 'textarea') role = 'text_area';
        else if (tag === 'input' && type === 'checkbox') role = 'checkbox';
        else if (tag === 'input' && type === 'radio') role = 'radio';
        else if (tag === 'button' || (tag === 'input' && ['button', 'submit', 'reset'].includes(type))) role = 'button';
        else if (tag === 'select') role = 'combo_box';
        else if (tag === 'a' && el.hasAttribute('href')) role = 'link';
        else if (el.isContentEditable) role = 'text_area';
        else if (tag === 'body' || tag === 'html') role = 'web_area';
        const label = (el.labels?.[0]?.innerText || el.getAttribute('aria-label') ||
            el.getAttribute('placeholder') || el.getAttribute('title') || '').trim().slice(0, MAX_LABEL);
        const editable = (textInput || tag === 'textarea' || secure || el.isContentEditable) &&
            !el.disabled && !el.readOnly;
        const element = {
            role,
            raw_role: [tag, type && `type=${type}`, el.isContentEditable && 'contenteditable']
                .filter(Boolean).join(' '),
            editable: Boolean(editable),
            multiline: tag === 'textarea' || (el.isContentEditable && role === 'text_area'),
            secure,
        };
        if (label) element.label = label;
        if (!secure && (textInput || tag === 'textarea')) {
            element.value_len = el.value.length;
            if (typeof el.selectionStart === 'number') element.caret = el.selectionStart;
        }
        out.element = element;
    }

    if (wantSelection) {
        if (secure) {
            out.selection = null;
        } else if ((textInput || tag === 'textarea') && typeof el.selectionStart === 'number') {
            out.selection = el.value.slice(el.selectionStart, el.selectionEnd).slice(0, MAX_TEXT);
        } else {
            out.selection = (globalThis.getSelection()?.toString() ?? '').slice(0, MAX_TEXT);
        }
    }
    return out;
}

api.runtime.onStartup.addListener(connect);
api.runtime.onInstalled.addListener(connect);
connect();
