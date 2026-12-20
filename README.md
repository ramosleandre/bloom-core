# Bloom

A desktop assistant: a shortcut opens a contextual pie menu, then Bloom prepares an action,
asks for clarification or approval when needed, and presents the result in its own window.

Epitech EIP project (2026–27). The current working prototype is on Linux, with Firefox and
Chromium/Chrome capture, a local model and approved local file outputs. macOS remains the
product target; a complete Mac/Windows release is not yet validated or packaged.

## Start here

[Getting started](docs/getting-started.md) covers a fresh checkout, system dependencies,
GNOME/browser setup, local model installation, launch modes and checks. All commands in
this README run from the repository root (the folder containing Makefile).

For the Python demo, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and make:

```bash
make setup
make check
make run
```

For the desktop UI, install Node.js 20.19+, npm, Rust/Cargo 1.86+ and the
[native prerequisites](shell/README.md), then:

```bash
make ui-setup
make ui
```

This launches the simulated demo, with real action selection and approval through the
Python pipeline. On GNOME Wayland, use the [optional GNOME adapter](shell/gnome/README.md)
and make ui-gnome for desktop-wide shortcut/cursor support.

For live assistants, follow the [first-time setup](docs/getting-started.md) first, then run
these in separate terminals at the repository root:

```bash
# Terminal 1: only if the local model server is not already running
make model-serve
```

```bash
# Terminal 2: GNOME Wayland; use make ui-live on a full X11 session
make ui-live-gnome
```

The GNOME launch targets select GDK_BACKEND=x11 themselves. The generic make ui target does
not install or activate the adapter. System libraries are installed separately from project
dependencies; make ui-setup does not install GTK/WebKit.

## What currently works

- On-demand browser context, with selection before document text, plus explicit text and
  local .txt/.md/textual PDF input.
- Eight actions: draft a reply, prepare a calendar file, summarize, translate, save a note,
  guided reading, revision sheet and quiz. Suggestions currently use transparent rules.
- Local generation through Ollama; no hosted API key is required. Notes do not need a model.
- Approved local Markdown drafts/notes and .ics exports. No automatic mail sending or online
  calendar updates.
- Cursor-following progress, dedicated clarification/approval/result windows, cancellation,
  retry, Activity recovery and local preferences. Minimize keeps Bloom running; closing
  the main window exits it.

The small model still makes semantic errors. Reading output uses selected source excerpts;
quiz distractors, translations, commitments and extracted dates need review. Long documents
are truncated for generation. See [behavior and limits](docs/local-assistants.md).

## Configuration and commands

Copy .env.example to .env if needed; launch targets load it. Live targets explicitly select
live mode. Local settings include BLOOM_MODEL, BLOOM_OLLAMA_URL, BLOOM_AUDIT_PATH and
BLOOM_OUTPUT_DIR. Defaults and custom-model setup are documented in
[Getting started](docs/getting-started.md#configuration-and-local-data). Never commit .env,
.bloom/, model weights or personal context/output files.

make help lists all commands. Useful checks:

```bash
make check
make ui-check
make ui-build
npm --prefix shell test
```

Install the Playwright browser before the last command; see the
[PR checks](docs/getting-started.md#checks-before-a-pr). make ui-preview / make ui-live-preview
are optional browser development previews; they do not provide the native desktop overlay.

## Project map

| Folder | Responsibility |
|---|---|
| src/bloom/core/ | Contracts, policy, pipeline and audit |
| src/bloom/decision/ | A: ranking, risk and model adapters |
| src/bloom/context/ | B: context assembly |
| src/bloom/surface/ | C: capture, action catalog, preparation and execution |
| src/bloom/interface/ and shell/ | D: bridge, React/TypeScript UI and Tauri integration |
| src/bloom/app.py | Composition of the blocks |
| tests/ and lab/ | Tests, fixtures and recorded measurements |
| docs/ | Architecture, roadmap, decisions, setup and evidence |

## Documentation

- [Getting started](docs/getting-started.md): teammate installation and first successful run
- [Shell guide](shell/README.md): UI development, components, IPC and native setup
- [Live assistants](docs/local-assistants.md): capture, actions, data, limits and advanced checks
- [Model instructions](docs/model-instructions.md): task prompts and current output formats
- [Architecture](docs/architecture.md), [roadmap](docs/roadmap.md) and [current progress](PROGRESS.md)
- [Hard problem](docs/hard-problem.md): research question and evaluation criteria
- [Decisions](docs/adr/) and [validation evidence](docs/evidence/README.md)
- [Contributing](CONTRIBUTING.md) and [agent instructions](AGENTS.md)
