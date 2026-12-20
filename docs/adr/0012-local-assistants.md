# 0012 · Local message and study assistants

- Date: 2026-12-18
- Status: accepted for implementation by the user

Reuse the existing core ports, Tauri overlay and authenticated bridge. Add real Surface and
ContextAssembler implementations, a local Ollama Generator, and content-based ranking.
Composition remains in app.py. No core contract fields are changed.

The eight live actions are reply.draft, calendar.add_event, text.summarize, text.translate,
notes.save, study.explain, study.sheet and study.quiz. Generation prepares content before
approval; filesystem writes happen only in execute. User text is untrusted and LOCAL_ONLY.
The Ollama endpoint is restricted to loopback and redirects are forbidden.

Capture uses the system GJS/AT-SPI bindings, with a bounded traversal and process timeout.
There is no simulated Ctrl+C or remote desktop input. Missing capture requests explicit
input. File import uses bounded local text files and system pdftotext for textual PDFs.
Desktop application capture must be validated separately from browser integration tests.

Local artifacts use fixed action-controlled filenames in the configured output directory;
model output never selects an executable, command or output path. Existing mock mode remains
available. The bridge adds live interaction messages and regenerates its TypeScript schema.

The optional model installer uses zstandard through uv's isolated script dependencies to
stream the official CPU runtime without storing its large GPU archive. Runtime and models
live under ignored .bloom/. It binds loopback and disables Ollama cloud. Normal app startup
never downloads a model or silently substitutes a hosted service.
