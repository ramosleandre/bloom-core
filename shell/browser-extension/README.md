# On-demand browser capture

Firefox can also use native AT-SPI capture after `make capture-setup`, without an add-on.
The connector targets Firefox and Chromium/Chrome, with the same extraction and local host. No third-party
API/account is required by Bloom. The browser asks for site permissions once at installation.
The extension reads a page only in response to a native Bloom capture request, and only when
its browser window is focused. Selections take priority over the visible main document.
Password inputs are never read. Internal pages and built-in PDF viewers are restricted by
the browser; use explicit local PDF import in Bloom for those documents.

Run `make browser-setup` from the repository root. It registers the native messaging host
for the current user's normal Firefox, Chromium and Google Chrome installations.

- Chromium/Chrome: enable Developer mode on chrome://extensions and load
  shell/browser-extension/ from the repository root as an unpacked extension.
- Firefox: load `.bloom/firefox-extension/manifest.json` using about:debugging → This Firefox →
  Load Temporary Add-on. Temporary add-ons must be reloaded after a browser restart. Signing
  and permanent distribution are separate release tasks.

After host installation, click the extension toolbar button once if it previously failed
to connect. Browser installation/profile policies and sandboxed distributions need separate
validation. The normal desktop shortcut then uses the connector without copy/paste.

The native host uses a same-user 0700 runtime directory and per-process Unix socket. Browser
content is not stored by the connector. The Python Surface queries it before falling back
to bounded AT-SPI capture. Missing capture requests explicit text rather than pretending to
have read the current document. A still-connected browser must be focused to supply context.
