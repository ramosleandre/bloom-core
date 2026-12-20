"""Register the local capture host; browser extension loading remains an explicit one-time step."""

import base64
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
manifest = json.loads((root / "shell/browser-extension/manifest.json").read_text())
identifier = "".join(
    chr(ord("a") + int(char, 16))
    for char in hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
)
host = root / "src/bloom/surface/scripts/browser_host.py"
host.chmod(0o755)
base = {
    "name": "com.bloom.capture",
    "description": "Bloom on-demand local capture",
    "path": str(host),
    "type": "stdio",
}
for folder, data in [
    (
        Path.home() / ".mozilla/native-messaging-hosts",
        {**base, "allowed_extensions": ["bloom-capture@bloom.local"]},
    ),
    (
        Path.home() / ".config/chromium/NativeMessagingHosts",
        {**base, "allowed_origins": [f"chrome-extension://{identifier}/"]},
    ),
    (
        Path.home() / ".config/google-chrome-for-testing/NativeMessagingHosts",
        {**base, "allowed_origins": [f"chrome-extension://{identifier}/"]},
    ),
    (
        Path.home() / ".config/google-chrome/NativeMessagingHosts",
        {**base, "allowed_origins": [f"chrome-extension://{identifier}/"]},
    ),
]:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "com.bloom.capture.json").write_text(json.dumps(data, indent=2))
    print("Registered", folder)
firefox = root / ".bloom/firefox-extension"
firefox.mkdir(parents=True, exist_ok=True)
for source, target in [("manifest.firefox.json", "manifest.json"), ("background.js", "background.js")]:
    (firefox / target).write_bytes((root / "shell/browser-extension" / source).read_bytes())
print("Firefox: about:debugging → This Firefox → Load Temporary Add-on:", firefox / "manifest.json")
print("Chromium: chrome://extensions → Developer mode → Load unpacked:", root / "shell/browser-extension")
print("The extension reads only the focused tab in response to Bloom, after one-time site permissions.")
