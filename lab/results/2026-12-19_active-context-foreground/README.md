# Active context and foreground native checks

Date: 2026-12-19. Fedora GNOME Wayland, existing optional Bloom adapter.

The reports copy the user-scope memory.peak, memory.max and memory.events for complete
successful native checks, including Python, Vite, the WebKit driver, Tauri windows and a
separate GTK peer application. They are not steady-state product RAM measurements.

- native-desktop.json: default GNOME path; foreground completion/recreation and priority
  release passed. Simulated physical pointer movement was explicitly skipped because GNOME
  ignores XWayland warps; its real mouse path still needs manual validation.
- native-x11.json: forced X11 root-cursor path; the same foreground/lifecycle checks and
  changing overlay coordinates passed. Production configuration was not modified.

Reproduce sequentially, without native compilation or real inference running:

```bash
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  uv run python shell/scripts/test_native_execution.py
systemd-run --user --scope --collect --unit=bloom-native-check \
  --property=MemoryMax=1100M --property=MemorySwapMax=128M \
  env BLOOM_NATIVE_X11=1 uv run python shell/scripts/test_native_execution.py
```

The model endpoint is a controlled local HTTP response. No real weights are loaded. Zero
OOM events in these bounded checks do not establish long-duration resource behavior.
