# Processing flow native resource observations

Date: 2026-12-19. Host: Fedora GNOME Wayland with the existing optional Bloom GNOME adapter.
These are complete opt-in Tauri/WebKit test scopes, not steady-state application benchmarks.

- native-desktop.json: default desktop/adapter path. Lifecycle, focus, dimensions, result
  reveal and menu restoration passed. GNOME did not move its actual pointer for XWayland
  warps; scripted physical movement is explicitly skipped.
- native-x11.json: BLOOM_NATIVE_X11=1 disables GNOME detection only in the isolated test
  process. The same lifecycle checks passed, including actual overlay movement after X11
  root-pointer updates. Production configuration was not changed.

Raw reports come from memory.peak, memory.max and memory.events of the test's user scope:

```bash
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  uv run python shell/scripts/test_native_execution.py
# Run separately, with no inference/compilation in parallel:
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  env BLOOM_NATIVE_X11=1 uv run python shell/scripts/test_native_execution.py
```

Generation uses a controlled local HTTP response; no model weights are loaded. Scope peaks
include the driver, Vite, Python and native views. Zero OOM events in these checks do not
prove that every desktop workload is leak-free. See docs/evidence/processing-flow.md.
