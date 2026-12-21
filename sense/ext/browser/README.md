# `ext.browser`: the Sense browser extension

One WebExtension (Manifest V3) for Firefox and Chromium-family browsers. It is a Sense source:
it reads nothing until the daemon asks, through `sense-nmh` (the native-messaging bridge,
`sense/crates/sense-nmh/`), and then reports one `browser_tab` patch for the active tab of the
browser window that has the input focus. Specification: `sense/spec/extensions.md` (`ext.browser`).

| File | Role |
|---|---|
| `manifest.json` | one manifest for both families (`background.service_worker` for Chromium, `background.scripts` for Firefox) |
| `background.js` | connection to the bridge, the closed set of reads, the page script |
| `install.sh` | registers `sense-nmh` for Firefox, Chromium and Chrome, for the current user |

## What it reports, and when

| Signal asked by the daemon | Reported |
|---|---|
| `browser`, `document` | URL and title of the active tab (`http`, `https`, `file` pages only) |
| `selection` | the exact selection, from the frame the user is in (or the top document); in a text field or textarea, the selected part of its value |
| `focus.element` | the focused element: role, label, editable, `secure` for password and credential fields (never their value) |
| `document.text` | only when a client's capture names the deep read `document` (`sense capture --content document`): the page's main text |

The main text comes from the top document, in this order: a visible mail body (Gmail's `.a3s`,
or a `[role="document"]` inside the main region; the last visible one, which is the open message
of a thread), else the first `article`, `main` or `[role="main"]`, else the visible `p`, `h1`-`h3`,
`li` and `pre` outside `nav`, `aside`, `header` and `footer` (nested blocks counted once). It is the
rendered text (`innerText`): hidden elements and form field values are not in it. Every text is
cut in the page just above 64 KiB; the engine caps it at 64 KiB and marks it `truncated`.

Opt-outs, applied here and again in the engine: a private window reports `private: true` and
nothing else; `<meta name="desktop-context" content="none">` reports the hint and nothing else;
`content="metadata"` allows URL and title only; a focused secure field blocks the selection and the
page text. The daemon sanitizes and redacts every text (content class) and never keeps the page
text past the capture that asked for it.

The toolbar button reconnects to the bridge at once (Chrome may stop the service worker while it
waits between retries).

## Deadline

A capture that includes the browser needs **250 ms**, not the engine's 50 ms default: Firefox's
first read of a freshly loaded page varies between about 50 and 100 ms (Chrome stays near 20 ms),
and the answer then travels extension → `sense-nmh` → daemon. At 150 ms the browser test failed
one Firefox run in two; at 250 ms it passed three in three. Clients that want browser context
(Bloom's `observe`) pass `deadline_ms: 250`. The extension spends 60% of the deadline on the page and keeps the
rest for the trip back; when the page is too slow, it reports that the tab is focused but no URL,
title or text, because it could not read the page's `desktop-context` hint.

## Trying it

Install (`make -C sense browser-install`, then load the unpacked extension) as described in
`sense/spec/extensions.md`, `ext.browser`, "Installing it by hand". Then, with the daemon running:

```
sleep 3; sense capture --content document --card     # click back into the browser within 3 s
```

## Tests

```
make -C sense browser-test            # every installed browser
make -C sense browser-test b=firefox  # one
```

Headless, in a throwaway HOME, runtime directory and profile, with no display and no session bus,
against a real `sensed` on a private socket. The user's own browsers and profiles are not touched,
and every process the test starts is killed at the end. See `sense/tests/browser-test.py`.
