# Capture recovery and Firefox inline text (2026-12-20)

## Report and diagnosis

The user launched make model-serve and make ui-live-gnome correctly, but received the
missing-context question after selecting text in Firefox. They subsequently reported that
manual input completed the request and capture worked again, after an earlier attempt in
unsupported Discord. The known single-active-request behavior explains that sequence:
Ctrl+Space restores a pending question instead of capturing another app. This was not a
model-generation error. The former “select text and try again” message did not explain the
need to cancel first; it now does. There is no new recapture command or shortcut behavior.

Desktop checks found GNOME adapter ACTIVE/protocol 1 and accessibility enabled. The normal
Firefox connector had no connected host, making the native accessibility fallback relevant.
No actual user page text or titles were logged. Neither restarting model setup nor loading
weights was needed for diagnosis.

## Separate reproduced capture bug

Plain text passed in isolated Firefox and in a combined foreground-Firefox/native-Tauri
controller probe. A more realistic synthetic paragraph containing strong text and a link
failed: Firefox represents those inline children as embedded objects (U+FFFC). The reader
discarded the paragraph and could return an unrelated unselected paragraph instead. With no
other readable text it would request explicit input. The old plain-paragraph tests missed it;
this is not evidence that the visual redesign itself caused the reported pending request.

The reader now resolves inline text through AT-SPI Hypertext/Hyperlink objects, retaining
partial selected ranges. Paragraph/container handling preserves multi-paragraph boundaries.
An unreadable selection cannot silently fall back to another paragraph. Active-document
identity checks, hidden-tab exclusion, password protection and existing depth/time/text
limits remain. No clipboard read, model/prompt change, new dependency or pie/UI-style change.

## Actual verification

- make check: 85 Python tests pass, plus formatting, lint, types and four import contracts.
  Two new real-bridge cases verify missing capture → manual answer or cancel → fresh Firefox
  capture, preserving execution identity. Concurrent start cannot overwrite the pending input.
- Capture Node suite: 16 cases pass, including rich full/partial selection, unselected rich
  text, unreadable-selection rejection, hidden documents/passwords and previous tab guards.
- Actual Firefox native AT-SPI: document, full paragraph, partial strong/link selection,
  multi-paragraph selection and newer-lesson/older-article isolation pass on synthetic pages.
- Actual Firefox extension/native-host path: the same updated fixture and range checks pass.
- Combined real Firefox + Tauri probe: selected rich text matches both direct capture and the
  request started through the native trigger event while Firefox is in front. The normal
  preparation overlay runs; the bridge reaches choice with the correct source, not the
  missing-context question. This is controller/event injection, not physical key synthesis.
- Frontend generated contracts, formatting and types pass. No frontend product code changed.

Firefox checks ran separately under 1,000 MiB scopes. The combined native probe used a
1,200 MiB scope, reported zero OOM/kill events and loaded no real model. It was a one-time
extension of the existing native harness; permanent regressions are in the bridge/reader
suites and updated Firefox capture fixture. Physical keyboard input, the user's actual
Discord window and arbitrary signed-in sites are not newly certified by these fixtures.

## Repeat

From the repository root, after existing desktop/browser test prerequisites:

```bash
make check
npm --prefix shell run test:capture
BLOOM_FIREFOX_NATIVE=1 make browser-test-firefox
make browser-test-firefox
```

Run heavy checks sequentially with memory limits, without inference/native compilation
alongside them. For manual acceptance: begin in an unsupported app, confirm a context
question appears, move to Firefox and note that Ctrl+Space restores it. Cancel that action,
select a formatted paragraph in Firefox and use the shortcut again. It should capture a
fresh source. Repeat by supplying manual context instead of cancelling the first request.
