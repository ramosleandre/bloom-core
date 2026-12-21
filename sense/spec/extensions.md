# Extension sources (the same on every OS)

Extensions run inside another program and connect out to the daemon with the source protocol
(`02-sources.md`). They are the highest-quality sources for the applications they cover, and they
are **portable by construction**: one browser extension serves macOS, Windows and every Linux
desktop. Where the operating system is stingy (Wayland, Electron apps), extensions fill the gap.

Order of value: browser, then shell, then editor, then mail.

General rules:

- An extension translates its host's objects into observations. No logic, no storage, no network.
- It authenticates with the token placed in its configuration at install time.
- It applies the exclusions sent in `source.welcome` at the source, so excluded content never
  leaves the host program.
- It degrades silently when the daemon is absent: reconnect with backoff, never show errors to the
  user of the host program.

## `ext.browser`

One WebExtension (Manifest V3) for Chromium-family browsers and Firefox. Channel `app_extension`.

| Signal | How |
|---|---|
| `browser.windows`, `browser.tabs`, `active_tab`; `tab.activated`, `tab.navigated`, `tab.closed` | `tabs` and `windows` events in the background worker |
| `document.url`, `document.title`, `document.page_meta` | tab data; a content script reads canonical link, Open Graph and JSON-LD metadata |
| `selection.text` (exact), `focus.element` | content script: `selectionchange`, active element descriptor (tag, type, editable, label, `secure` for password and credential fields) |
| reads: Selection, Surrounding, Visible, Document, Structure | content script on request: visible text, readable-article extraction, heading and link outline, form field list (labels only, never values of secure fields) |

- **Bridge.** Browsers only let an extension talk to a local program through native messaging.
  `sense-nmh` is that program: the browser starts it, it relays between stdio and the daemon
  socket. Its manifest is installed per browser and per OS (a JSON file in a browser-specific
  directory on macOS and Linux, a registry key on Windows); the installer owns that table.
- **Correlating with OS windows.** The extension does not know OS window ids. The reducer attaches
  the active tab of the browser's focused window to the OS-level focused window when both report
  the same application as focused and the titles agree.
- **Provider hint.** A page carrying `<meta name="desktop-context" content="none">` is reported as
  excluded (no URL, no content); `content="metadata"` allows URL and title only
  (`08-open-protocol.md`).
- **Private windows.** Not enabled there. If the user enables it, the extension still reports
  `private: true` and no content.
- **Permissions.** `nativeMessaging`, `scripting`, and host access to `http`, `https` and `file`
  pages, granted at install. `activeTab` cannot serve Sense: it is granted by a gesture inside the
  browser (toolbar button, browser shortcut), and the user's gesture here is a desktop hotkey the
  browser never sees. `tabs` is not needed: host access already shows the URL and title of the
  pages the extension may read, and hides them for the others.
- Page content is untrusted data. The content script never evaluates anything received from the
  daemon; requests are a closed set of read kinds.

### Status (21 December 2026): needed, and a prototype exists

**Why it is needed, measured.** With the `linux.atspi` source working (selection read in 14 to
19 ms in GNOME Text Editor and a terminal, password fields recognised), Firefox still failed: it
sent no focus event and showed about 22 accessible elements, all browser chrome, none from the page.
Firefox on Linux only builds its accessibility tree for page content when it detects an assistive
technology (`org.gnome.desktop.interface toolkit-accessibility` or a running screen reader). Sense
does not turn that desktop-wide switch on by default (`platform-linux.md`, "`linux.atspi` in detail":
at most an explicit, opt-in "deep accessibility" setting, not built yet), so by default accessibility
cannot be the way to read web pages. Chromium and Electron applications (Chrome, VS Code, Discord, Slack) are expected to behave the
same way; not measured yet. Test: `python3 sense/tests/manual-panel.py`, step 3. With the switch on
(`--deep-a11y`, the opt-in path), `linux.atspi` does read the Firefox selection (18 ms) and recognises a
web password field: accessibility remains a valid fallback for users who enable it.

**What already exists.** Branch `proto_bloom` (block D's prototype, December 2026) contains a working
browser extension for Firefox and Chromium, outside Sense:

| File on `proto_bloom` | What it does | Reuse for `ext.browser` |
|---|---|---|
| `shell/browser-extension/background.js`, `manifest.json`, `manifest.firefox.json` | Manifest V3; on a request, checks the browser window is focused, then runs a script in the active tab: the selection, else the main content (`article`, `main`, mail bodies), plus title and URL, capped at 48,000 characters | Keep the focus check and the selection read. Add: `selectionchange` and tab events, the `secure` element descriptor, the provider hint, private windows, and the closed set of read kinds. Main content becomes the `Document` read, served only on request |
| `src/bloom/surface/scripts/browser_host.py` | Native messaging host: a 0700 per-user directory, one Unix socket per browser process, one request at a time, 2 s deadline, request ids checked | Becomes `sense-nmh`: relay to the Sense daemon socket with the source protocol instead of serving its own socket |
| `shell/scripts/browser_setup.py` | Registers the native messaging manifest for Firefox, Chromium and Chrome for the current user | The installer table described under **Bridge** above |

Their README documents the install steps (unpacked extension in Chromium; temporary add-on in Firefox,
which must be reloaded after each browser restart until the add-on is signed).

**Direction (block C, 21 December 2026; to agree with block D):** Sense builds its own extensions,
as Sense sources that follow this file and the source protocol. The `proto_bloom` extension is a
reference to learn from, not the base. One extension per browser in the end: agree with block D
which one Bloom ships before both are installed side by side.

### Status (21 December 2026, later): first slice built

`sense/ext/browser/` (the extension, one `manifest.json` for both families) and
`sense/crates/sense-nmh/` (the bridge). Level 1 only: the extension reads nothing until the daemon
sends `source.read`, then reports, for the active tab of the browser window that has the input
focus, one `browser_tab` patch: URL, title, exact selection, focused element descriptor, private
flag and provider hint. Not built yet: tab events and level 2, `page_meta`, the deep reads
(Surrounding, Visible, Document, Structure), Windows registry keys, the install-time token.
(The Document read was added since: see the next Status.)

Decisions taken while building it:

- **One patch per tab.** The facts of a tab travel together (`BrowserTab` in
  `sense-schema/src/browser.rs`), and the engine attaches them to the focused OS window, or drops
  them, as a whole, when the snapshot is built. Attaching needs the focused application to be a
  browser (`app-profiles`) and its window title to contain the tab title. With no window-level
  source connected there is nothing to contradict the browser, which then decides alone with its
  own focus check. Once attached, the precedence table decides field by field.
- **Opt-outs twice.** Private window, `none` and `metadata` hints and secure fields are applied by
  the extension and again by the engine. A page whose scripts the browser forbids (its own pages,
  the extension store) cannot show a hint: URL and title only. A page that does not answer within
  the deadline: nothing.
- **The bridge owns the hello.** `sense-nmh` announces `ext.browser` itself, forwards only
  `source.read` and the welcome to the extension and only `source.result` and `source.observe` to
  the daemon, re-encoded from the typed protocol. It stays alive while the daemon is absent and
  reconnects with backoff, so the browser keeps its port open and shows nothing.
- **Several browsers at once.** Each running browser starts its own bridge; the daemon accepts
  several connections with one source id and asks all of them. A browser whose window does not
  have the focus answers nothing.
- Native-messaging host name `local.bloom.sense`; Firefox add-on id `sense-browser@bloom.local`;
  the Chromium id is fixed by the `key` in the manifest (`inimacpbphcgcjbfkkcamikfamfbmljj`).

**Measured (Fedora, GNOME, Wayland; Firefox 162 and Chrome 159, each in a throwaway profile and
home, against a daemon on its own socket and cut off from the accessibility bus).** Local test pages
with a selected sentence, a textarea selection, a focused password field, and the two hints: all
five behave as specified in both browsers, headless and, for Firefox, in a visible window. The
extension answers a read in 10 to 15 ms in Firefox and 3 to 9 ms in Chrome, inside the default
50 ms capture deadline. Both browsers keep the background alive past 45 s of idleness (the open
native port keeps it). Firefox in permanent private mode does not run the extension at all.
Not verified in a real browser: a private window with the extension allowed there (covered by
engine tests only), and a browser losing the focus to another application (a test window took
the focus for only a moment). Attaching to the focused window needs `linux.gnome`, which was not
installed in that session: engine tests only.

**Installing it by hand (development).**

1. `make -C sense browser-install`: builds `sense-nmh`, copies it to `~/.local/share/sense/`,
   registers `local.bloom.sense` for every installed Firefox, Chromium and Chrome. It prints the
   files it wrote. `make -C sense browser-uninstall` removes them.
2. Chromium or Chrome: `chrome://extensions`, Developer mode, Load unpacked, `sense/ext/browser`.
   The card shows the id above. For `file://` pages, also switch on "Allow access to file URLs".
3. Firefox: `about:debugging#/runtime/this-firefox`, Load Temporary Add-on, `sense/ext/browser/manifest.json`.
   Temporary: load it again after each Firefox restart, until the add-on is signed. In
   `about:addons`, Sense, Permissions: check that access to websites is allowed.
4. Start the daemon (`cargo run -p sensed -- --dev-no-indicator`), select text in a web page,
   then from another terminal run `sense capture --card` with the browser window still focused,
   for instance `sleep 3; sense capture --card` and click back into the browser. The card shows
   `document: <url>` and the selection in a `<selection source="ext.browser" …>` block.
   With nothing selected, `sense capture --content document --card` also shows the page or mail
   text in a `<document source="ext.browser" trust="third-party">` block.

### Status (21 December 2026, evening): page text, real-browser tests, robustness

Added after an independent review of the first slice:

- **Page and mail text, on request.** A capture that names the deep read `document`
  (`content: [{ "kind": "document" }]`; `sense capture --content document`) makes the engine ask
  sources for `document.text`, and only then does the extension read the top document's main
  text: a visible mail body (Gmail `.a3s`, a `[role="document"]` inside the main region), else
  `article`/`main`/`[role="main"]`, else the visible `p`, `h1`-`h3`, `li`, `pre` outside
  `nav`, `aside`, `header`, `footer` (the order of `proto_bloom`'s extension, which works on real
  mail). Served as `document.text`: content class, sanitized, redacted and capped by the core,
  excluded for private windows, the `none` and `metadata` hints and a focused secure field,
  dropped from ambient reports, never kept past its capture, fenced in the card as
  `<document trust="third-party">`. `want: ["document"]` alone still returns URL and title only:
  the body is never pushed with every capture (`09-exposing-context-to-agents.md`, "small first").
- **Sources read in parallel.** Each source of a capture runs on its own thread with the whole
  deadline; answers are applied in a fixed order; a late answer is dropped and reported as a
  timeout. The browser no longer gets only what the other sources left of the 50 ms.
- **Stale tab.** Outside the on-request level, a capture clears the browser tab before asking,
  and an ambient "not focused" report clears it, so a browser the user left leaves nothing behind.
- **Sizes.** Texts are cut in the page just above 64 KiB; the selection and the focused element
  come only from the frame the user is in (or the top document). The bridge skips a frame that is
  too large or not JSON and keeps relaying.
- **Bridge blocking.** `sense-nmh` no longer holds its connection lock while writing; writes to
  the daemon time out after 1 s and the connection is remade. The daemon gives writes to a source
  250 ms and drops a source that does not take them.
- **Reconnect.** The toolbar button reconnects at once (Chrome may stop the worker between
  retries).

**Tested in real browsers:** `make -C sense browser-test` (`sense/tests/browser-test.py`) runs
Firefox 162 and Chrome 159 headless, each in a throwaway HOME, runtime directory and profile with
no display and no session bus, against a real `sensed` on a private socket, the bridge registered
by `install.sh`, and the extension loaded through Marionette (Firefox) or DevTools
`Extensions.loadUnpacked` over a pipe (Chrome). Checked in both: exact selection, partial
selection across inline formatting and a link, textarea selection, password field secure and
unread, hints `none` and `metadata`, article, mail-like and fallback page text, the 64 KiB cap,
and a background tab never reported. All pass; the extension answers in 6 to 20 ms in Chrome and
13 to 55 ms in Firefox (the slowest is the first read of a fresh page; the test uses a 1 s deadline
to stay stable on slow machines). The test caught one bug while it was written: Firefox content
scripts run in a sandbox, so `globalThis.top === globalThis` was never true and the page text was
never read there.

Still not verified in a real browser: a private window with the extension allowed there, a
browser losing the focus to another application, the toolbar reconnect after Chrome stops the
worker (the listener is registered in both browsers, since the extension runs), and attaching to
the focused OS window with `linux.gnome` (engine tests only).

## `ext.shell`

Hooks for zsh, bash and fish (`precmd`/`preexec` or equivalents), installed by one line in the
user's shell configuration.

| Signal | How |
|---|---|
| `terminal.cwd`, `terminal.last_command`, `last_exit`, duration; `terminal.command` events | the hook calls `sense emit` (or writes to the socket directly where the shell can) after each command |
| `terminal.vcs` | derived in the core from `cwd` by reading `.git/HEAD` (no command executed) |

The tty is included so the reducer can attach the shell to the terminal window in focus. Commands
are `content`-class data: they can contain secrets typed on the command line. Lines starting with a
space are skipped, following the shell history convention.

## `ext.vscode`

A VS Code extension; it also runs in forks that keep the extension API (Cursor, VSCodium).

| Signal | How |
|---|---|
| `editor.workspace`, `file`, `language`, `selection`, `visible_range` | `window.activeTextEditor`, selection and visible-range change events |
| `editor.diagnostics_count`, `vcs` (branch, dirty) | diagnostics API; the built-in Git extension's API |
| reads: Selection, Surrounding, Visible, Document | the document model, directly |

Node can open Unix sockets and named pipes, so no bridge is needed.

## `ext.mail` (later)

Thunderbird accepts WebExtensions with mail-specific APIs (displayed message: subject, sender,
recipients, body). It reuses the browser extension's transport and bridge. Apple Mail is covered by
`macos.scripting`; Outlook by a later Windows-specific source.

## Compositor-side helpers

`ext/gnome-shell` and `ext/kwin` are extension sources too, but they are Linux-specific and are
specified in `platform-linux.md`.

## Candidates, not planned

JetBrains IDE plugin, LibreOffice (UNO), Obsidian, Slack or Discord (no supported extension API:
they stay on OS-level sources).
