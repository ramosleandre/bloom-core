# Getting started

All commands below run from the repository root: the folder containing Makefile,
pyproject.toml and shell/. Paths in commands are relative to that folder. Markdown links
are relative to their containing document. Each teammate installs their own dependencies,
browser host and desktop adapter; a working setup on another machine does not configure yours.

## Choose a mode

| Mode | Command | What runs |
|---|---|---|
| Terminal demo | make run | Python pipeline with simulated context/actions |
| Desktop demo | make ui, or make ui-gnome on GNOME Wayland | Tauri UI and real choices/approval; simulated context/actions |
| Live desktop | make ui-live, or make ui-live-gnome on GNOME Wayland | Browser context, local generation and approved local files |
| Browser preview | make ui-preview or make ui-live-preview | Layout/bridge development; desktop overlay/global shortcut require Tauri |

The currently validated desktop is Linux (Fedora/GNOME and X11 paths). macOS is the product
target and has native implementation work, but no complete Mac validation. Windows/WSL and
other Wayland compositors do not have the same validation. Do not assume that opening the UI
in WSL proves that desktop-wide capture, cursor placement or shortcuts work there.

## 1. Run the core first

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and make. uv provisions
Python 3.13 for the project.

```bash
make setup
make check
make run
```

This needs no model, API key, browser extension or native UI libraries. The demo prints the
pipeline outcome and writes an audit under ignored .bloom/. It does not send mail.

## 2. Install desktop dependencies

Install Node.js 20.19+ with npm and Rust/Cargo 1.86+. Fedora native dependencies:

```bash
sudo dnf install gcc-c++ make pkgconf-pkg-config gtk3-devel webkit2gtk4.1-devel openssl-devel librsvg2-devel dbus-devel gjs poppler-utils
make ui-setup
```

System packages need a separate install: make ui-setup installs Python/npm dependencies,
not GTK/WebKit or the compiler. poppler-utils supplies pdftotext for textual PDF import.
For other distributions, use the [Tauri native prerequisites](https://v2.tauri.app/start/prerequisites/).

For a desktop demo on X11, run make ui. For GNOME Wayland, install the adapter below and
run make ui-gnome. No local model is needed for the demo.

## 3. Configure the desktop and browser for live use

On GNOME Wayland:

```bash
make capture-setup
make gnome-setup
```

Follow any logout/login instruction, then verify the extension:

```bash
make gnome-status
```

The adapter must report ACTIVE and protocol 1. The packaged extension targets GNOME Shell
46; check your Shell version rather than assuming compatibility with every Fedora release.
See [GNOME adapter setup/troubleshooting](../shell/gnome/README.md). It supplies desktop-wide
cursor coordinates and the shortcut, including when Bloom is minimized. X11 sessions do not
need that adapter. The GNOME launch targets already set GDK_BACKEND=x11; do not add it again.

Register the browser connector for your own checkout:

```bash
make browser-setup
```

Then load the extension in each browser you use:

- Chrome/Chromium: chrome://extensions → Developer mode → Load unpacked → select
  shell/browser-extension/ from this checkout.
- Firefox: about:debugging → This Firefox → Load Temporary Add-on → select
  .bloom/firefox-extension/manifest.json. Reload it after each browser restart.

See [connector details](../shell/browser-extension/README.md). Firefox also has a native
AT-SPI fallback with GNOME accessibility enabled; it does not need an add-on. Sandboxed
browser packages and signed-in mail layouts still need separate validation. Rerun
make browser-setup if the checkout moves: native-host registration points to its location.

## 4. Install and launch the local model

The default is qwen2.5:1.5b. Setup downloads the project-local CPU Ollama runtime and weights
under ignored .bloom/; allow at least 1.2 GB disk space plus space for native builds.
The managed runtime download currently targets Linux x86_64; other architectures need
separate runtime setup and validation.

```bash
make model-setup
```

Start the service in a separate terminal and keep it running:

```bash
make model-serve
```

The Linux launcher requires a user systemd session and limits the model to 2 GiB RAM,
128 MiB swap, one model and one request. Do not start another server if one already owns
port 11434. An independently managed Ollama service needs its own resource limits.
Do not run native compilation alongside inference on machines with limited RAM.

In another terminal, at the same repository root:

```bash
make ui-live-gnome
# On a full X11 session, use make ui-live instead.
```

No hosted API key is needed. make doctor reports available tools and local models; if it
cannot find the model, check whether the service is running before downloading it again.
Restarting the PC requires starting the model service again; setup/download is not repeated.

## 5. Try a complete interaction

1. In Firefox/Chromium, select a paragraph on a normal article page and press Ctrl+Space.
2. Choose an action in the pie. While preparation runs, a small status follows the pointer.
3. Answer any clarification. Questions, approval and results use a dedicated window.
4. Try Save a note: inspect/edit the content and approve. A local file path appears.
5. Close the result, then click its Activity entry to reopen it with the original source.
6. Minimize the main window and repeat the shortcut. Closing the main window exits Bloom.

The main page's Use specific text or a local document disclosure exposes all eight actions
and manual text/file input. Without new input, these explicit actions can reuse the last
captured context; the interface identifies it. Capture context/the shortcut requests a new
capture. A result's Another action on this context intentionally reuses its frozen source.
The information button beside an Activity entry opens its approval/timing/technical details.

If capture fails in an unsupported app, its text question stays pending. Moving to Firefox
and pressing the shortcut reopens that same question. Enter text to finish it, or click
Cancel current action, focus the browser and trigger a fresh capture. Closing the window
alone leaves the request pending.

Notes/drafts and .ics exports save locally after approval; Bloom does not send mail or add
an online calendar event. Notes can run without a model. Generated drafts, dates, translations
and quiz alternatives still need review. Reading modes use selected source excerpts, not
unrestricted synthesis. See [live behavior and limits](local-assistants.md).

## Configuration and local data

Optionally copy .env.example to .env. The Makefile's app launch targets load .env; --live
on live targets overrides BLOOM_MODE=demo. Direct uv commands do not automatically load
.env: use uv run --env-file .env when needed. For a custom model, export BLOOM_MODEL in
both setup/service and app terminals; model-setup/model-serve do not load .env themselves.

Defaults are BLOOM_MODEL=qwen2.5:1.5b, BLOOM_OLLAMA_URL=http://127.0.0.1:11434,
BLOOM_AUDIT_PATH=.bloom/audit.jsonl and BLOOM_OUTPUT_DIR=.bloom/outputs. The companion
.bloom/audit.executions.json holds source snapshots for recent executions. UI preferences
are stored locally by the webview. Moving or customizing the audit path also moves its
companion snapshot location.

Do not commit .env, .bloom/, real source text, model weights, browser profiles or private
outputs. Curated lab/results/ evidence uses synthetic data. Historical raw logs can include
host-specific paths; they are observations, not reusable launch instructions.

## Checks before a PR

```bash
make check
make ui-check
make ui-build
npm --prefix shell exec -- playwright install chromium
npm --prefix shell run test:capture
npm --prefix shell test
BLOOM_MODE=live BLOOM_REAL_MODEL=0 npm --prefix shell test -- --grep 'live mode writes|execution windows reopen'
```

The default browser suite uses mocks/controlled HTTP, not real model weights. Connector tests
require browser setup; live note/recovery tests save actual temporary files without inference.
The optional real-model test is separate and documented in [live checks](local-assistants.md).
Playwright normally manages its own browser. Only set BLOOM_CHROMIUM_EXECUTABLE if you choose
an existing installed binary; use its path on your machine, not another developer's cache.
Native tests need the Linux GUI/WebKit driver and are described in the live guide.

Troubleshooting: [shell/native setup](../shell/README.md), [GNOME adapter](../shell/gnome/README.md),
[browser capture](../shell/browser-extension/README.md). Current scope and limitations:
[PROGRESS.md](../PROGRESS.md). Architecture and component responsibilities:
[architecture](architecture.md). Contribution/review rules: [CONTRIBUTING.md](../CONTRIBUTING.md).
