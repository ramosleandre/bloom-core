# Interface refinement validation

Synthetic development evidence, 2026-12-19. No real browsing or personal source data.
Interpretation: [UI refinement evidence](../../../docs/evidence/ui-refinement.md).

## Final records

- browser-final.log: 18 passing default browser/design/capture/flow tests, three opt-in skips.
- live-final.log: two passing real note/history/question recovery cases, without inference.
- final-browser-memory.json: fresh bounded scope covering those two sequential commands.
  The 1,100 MiB cap was reached, with 15 max events and no OOM/kills; this is not a leak-free
  or unbounded-headroom claim.
- native-gnome-memory.json and native-x11-memory.json: actual WebKit/Tauri lifecycle checks,
  controlled HTTP generation and real temporary file saves. Both pass; X11 cursor movement
  passes. GNOME synthetic physical mouse warps are explicitly skipped.
- preservation.json: original legacy styles/pie and App's capture/IPC/shortcut/pie/controller
  code compare identically to the pre-refinement working tree; core contracts have no diff.
- pie-comparison.json: original/final PNG SHA-256 values for two accents × 1/3/5 actions;
  every pair is byte-identical.
- cleanup.json: zero resident model weights after checks; owned validation scopes inactive.
- screenshots/before and screenshots/final: browser-rendered synthetic main, preferences,
  execution and pie views. Final main uses a stub native bridge to display desktop layout.
  Native defaults are 1320 × 900 and 560 × 680; final minimums include 760 × 620 and 400 × 420.
- screenshots/native-x11-result.png: actual native saved-note result from the X11 lifecycle.

Intermediate reports retain their scope: browser-memory.json and live-memory.json predate
last copy cleanup; browser-before-final-layout-memory.json predates the final manual-input
placement. Failed initial invocations are explicitly named browser-initial-wrong-cwd-memory.json
and native-initial-label-memory.json; their harness issues were resolved, not hidden.

## Repeat checks

From the repository root, with the current frontend built:

```bash
make check
npm --prefix shell run check
npm --prefix shell run build
npm --prefix shell run test:capture
npm --prefix shell test
BLOOM_MODE=live BLOOM_REAL_MODEL=0 npm --prefix shell test -- --grep 'live mode writes|execution windows reopen'
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  uv run python shell/scripts/test_native_execution.py
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  env BLOOM_NATIVE_X11=1 uv run python shell/scripts/test_native_execution.py
```

Use the standard npm test entry point: the existing browser-extension fixture expects the
shell working directory. Use the installed Playwright browser or set BLOOM_CHROMIUM_EXECUTABLE.
Run heavy checks one at a time on this machine. Do not overlap native compilation and real
inference. No extra weights or dependencies were installed for this increment.
