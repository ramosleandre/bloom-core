// Sense source for web browsers: id `ext.browser`, channel `app_extension`, through `sense-nmh`.
// Specification: sense/spec/extensions.md (`ext.browser`) and sense/spec/02-sources.md.
//
// Rules this file keeps:
// - it reads only when the Sense service asks (on-request level: no background reading), and
//   only the active tab of the browser window that has the input focus; the page's main text
//   only when the read names `document.text`;
// - requests are a closed set (`source.read`); nothing received is ever evaluated, and page text
//   is sent as data;
// - only http, https and file pages are read; private windows report `private: true` and nothing
//   else; the page's `desktop-context` hint is obeyed; secure fields are described, never read;
// - it stores nothing, and stays quiet when the service is absent.

const api = globalThis.browser ?? globalThis.chrome;
const HOST = 'local.bloom.sense';
const RETRY_MS = [1000, 5000, 30000, 60000];
const READABLE = /^(https?|file):/;
const KNOWN_SIGNALS = new Set(['browser', 'document', 'document.text', 'selection', 'focus.element']);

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
    // Keep 40% of the deadline for the trip back (extension → bridge → daemon), so an answer,
    // even the tab facts alone after a slow page, still arrives before the daemon stops waiting.
    const budget = Math.max(10, Math.floor(Math.min(Number(deadlineMs) || 50, 5000) * 0.6));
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
    const wantText = asked.has('document.text');
    const page = await withDeadline(readTab(tab.id, wantSelection, wantElement, wantText),
        budget - (Date.now() - started));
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
    // A secure field has the focus: no content from the page at all.
    if (wantText && !page.secure && typeof page.text === 'string') facts.text = page.text;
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

async function readTab(tabId, wantSelection, wantElement, wantText) {
    const results = await api.scripting.executeScript({
        target: {tabId, allFrames: true},
        func: readFrame,
        args: [wantSelection, wantElement, wantText],
    });
    const frames = results.map((r) => ({frameId: r.frameId, ...(r.result ?? {})}));
    const top = frames.find((f) => f.frameId === 0);
    if (!top) return null;
    // The frame the user is typing or selecting in: it has the focus and its focused element is
    // not itself a frame. Otherwise the top document.
    const focused = frames.find((f) => f.focused && f.leaf) ?? top;
    const hints = [top.context, focused.context];
    const context = hints.includes('none') ? 'none' : hints.includes('metadata') ? 'metadata' : null;
    return {
        context,
        selection: focused.selection,
        element: focused.element,
        secure: Boolean(focused.secure),
        text: top.text,
    };
}

// Runs inside the page (the extension's isolated world), once per frame. It must be
// self-contained: it is serialized and injected. It returns plain data and never reads the
// value of a secure field.
function readFrame(wantSelection, wantElement, wantText) {
    // Texts are capped just above the engine's 64 KiB, so the engine still sees, and reports,
    // that they were cut, and an answer stays far below what the bridge relays.
    const MAX_TEXT = 64 * 1024 + 1;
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
    const leaf = tag !== 'iframe' && tag !== 'frame';
    // `window`, not `globalThis`: in a Firefox content script the global is a sandbox, not the page.
    const top = window.top === window.self;
    const out = {focused: document.hasFocus(), leaf, context, secure};
    if (context) return out;
    // The selection and the focused element come from one frame only: the one the user is in
    // (it has the focus and its focused element is not itself a frame), or the top document,
    // which stands in when no frame says it has the focus. Other frames send nothing of theirs.
    const mine = leaf && (out.focused || top);

    if (wantElement && el && mine) {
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

    if (wantSelection && mine) {
        if (secure) {
            out.selection = null;
        } else if ((textInput || tag === 'textarea') && typeof el.selectionStart === 'number') {
            out.selection = el.value.slice(el.selectionStart, el.selectionEnd).slice(0, MAX_TEXT);
        } else {
            out.selection = (globalThis.getSelection()?.toString() ?? '').slice(0, MAX_TEXT);
        }
    }

    // The main text, from the top document only, in the order that works on real pages: a
    // visible mail body (Gmail's `.a3s`, or a document region inside the main region; the last
    // one is the open message of a thread), else the article or main region, else the visible
    // paragraphs, headings, list items and code blocks outside navigation, headers and footers.
    // `innerText` is the rendered text: hidden elements and form field values are not in it.
    if (wantText && !secure && top) {
        const shown = (n) => n.getClientRects().length > 0 && (n.innerText ?? '').trim() !== '';
        const mail = [...document.querySelectorAll('[role="main"] .a3s, [role="main"] [role="document"]')]
            .filter(shown).at(-1);
        const main = document.querySelector('article, main, [role="main"]');
        let text;
        if (mail) text = mail.innerText;
        else if (main && shown(main)) text = main.innerText;
        else {
            const BLOCKS = 'p, h1, h2, h3, li, pre';
            text = [...document.querySelectorAll(BLOCKS)]
                .filter((n) => n.getClientRects().length > 0 && !n.closest('nav, aside, header, footer') &&
                    !n.parentElement?.closest(BLOCKS))
                .map((n) => n.innerText.trim())
                .filter(Boolean)
                .join('\n');
        }
        out.text = text.trim().slice(0, MAX_TEXT);
    }
    return out;
}

api.runtime.onStartup.addListener(connect);
api.runtime.onInstalled.addListener(connect);
// The toolbar button connects again at once. Chrome may stop the service worker while it waits
// between retries, and the pending retry dies with it; a click starts the worker and retries.
api.action.onClicked.addListener(() => {
    clearTimeout(timer);
    timer = null;
    attempt = 0;
    connect();
});
connect();
