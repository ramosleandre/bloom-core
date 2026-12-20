"""Read-only prerequisites for the Linux live assistants."""

import json
import shutil
import urllib.request

for command in ("uv", "node", "npm", "cargo", "gjs", "pdftotext", "pkg-config"):
    print(f"{command}: {shutil.which(command) or 'missing'}")
try:
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as response:
        print("Local models:", ", ".join(m["name"] for m in json.load(response)["models"]))
except OSError:
    print("Local model not ready. Run make model-setup.")
print("Native Firefox capture on GNOME: run make capture-setup once if accessibility is disabled.")
print("Browser capture: register with make browser-setup, then load the extension once per browser.")
print(
    "Firefox and Chromium targets require per-application validation; Adobe desktop requires Windows/macOS."
)
