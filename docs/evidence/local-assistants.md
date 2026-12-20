# Local assistants validation

Date: 2026-12-18. Scope: Firefox/Chromium capture, real message/reading actions and local
Ollama generation. Core contracts are unchanged. No remote-input/screenshot portal was used.

## Actual executions

- Official Ollama CPU runtime v0.40.24 and qwen2.5:1.5b downloaded under ignored .bloom/.
  Inference is loopback-only with cloud disabled. Actual requests produced a French summary,
  translation, passage explanation, revision sheet, schema-valid quiz, reply and calendar file.
- A fictional mail invitation was used to verify the reply, not merely the generic course
  fixture. The actual UI test clarified acceptance, generated a local draft, approved it and
  displayed its result, then generated a course quiz and exercised its correction controls.
- Firefox 137, isolated headless profile: actual temporary extension/native host captured a
  synthetic document and a selection. Source text was served locally, with no real account.
- Firefox 137, actual desktop window with accessibility enabled: native AT-SPI captured the
  document, a single paragraph and multiple selected paragraphs without an extension.
- Chromium testing binary, isolated profile: actual extension/native host captured the main
  article while excluding navigation, then captured exactly the selected paragraph.
- Native Tauri/WebKit window, using the existing unchanged Rust executable: connected in
  live mode, entered fictional text, approved note creation and displayed the actual saved
  file. The file contents and isolated audit record were checked. The window was closed.
  Rust sources/dependencies are unchanged in this increment. A subsequent complete native
  rebuild passed (`cargo build --locked --offline --jobs 2`); the same real-window/file smoke
  passed again using that new executable. Native tests passed (2; 1 opt-in D-Bus test ignored).
  The optional native GNOME contract test also passed separately in a private D-Bus session.

## Automated checks

- Python format/lint/types/architecture and tests are recorded in PROGRESS.md with final counts.
- The original eight browser regressions passed, together with the Chromium connector test.
- A separate live-mode UI test edited an approval and checked the actual file on disk.
- An opt-in real-model UI test exercised reply clarification and an interactive study quiz.
- Native host tests check on-demand exchange, stale response rejection and socket cleanup.
- Local-model HTTP tests verify loopback policy, protocol and rejection of remote model aliases
  before context is sent. Those protocol tests are distinct from the actual model runs above.
- Local PDF extraction was exercised with a generated textual PDF via system pdftotext.

## Practical limits

No universal application/site compatibility, calibrated intent accuracy or hotkey-to-menu
latency target is claimed. Gmail/Outlook account-specific layouts need user-profile validation.
Model context is conservatively limited to 4,000 UTF-8 bytes and PDF extraction to 20 pages /
48,000 characters; whole-document chunking and scanned-PDF OCR remain future work. Notes
preserve captured text beyond the model budget. Permanent Firefox extension distribution
requires signing; native Firefox capture is available independently. Writer and native Adobe
capture are outside this first browser-focused increment.
