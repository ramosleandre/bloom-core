#!/bin/sh
# Register (or remove) the Sense native-messaging bridge for the current user, for Firefox,
# Chromium and Google Chrome, on Linux and macOS. Nothing is written outside the user's home.
#
#   ext/browser/install.sh install PATH/TO/sense-nmh
#   ext/browser/install.sh uninstall
#
# The browsers start `sense-nmh` only for the extension ids listed in its manifest: the Firefox
# add-on id, and the Chromium id derived from the `key` in manifest.json.
# Loading the extension itself is a separate, manual step (see spec/extensions.md).
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="local.bloom.sense"
FIREFOX_ID="sense-browser@bloom.local"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="$DATA/sense"

# Chromium extension id: first 32 hex digits of the SHA-256 of the public key, 0-f mapped to a-p.
chromium_id() {
    key="$(sed -n 's/.*"key": *"\([^"]*\)".*/\1/p' "$HERE/manifest.json")"
    if command -v sha256sum > /dev/null; then sum="sha256sum"; else sum="shasum -a 256"; fi
    printf '%s' "$key" | base64 -d 2> /dev/null | $sum | cut -c1-32 | tr '0-9a-f' 'a-p'
}

# One line per browser: kind, the folder that shows the browser is installed, the manifest folder.
targets() {
    if [ "$(uname)" = "Darwin" ]; then
        app="$HOME/Library/Application Support"
        echo "firefox|$app/Mozilla|$app/Mozilla/NativeMessagingHosts"
        echo "chromium|$app/Chromium|$app/Chromium/NativeMessagingHosts"
        echo "chromium|$app/Google/Chrome|$app/Google/Chrome/NativeMessagingHosts"
    else
        echo "firefox|$HOME/.mozilla|$HOME/.mozilla/native-messaging-hosts"
        echo "firefox|$CONFIG/mozilla|$CONFIG/mozilla/native-messaging-hosts"
        echo "chromium|$CONFIG/chromium|$CONFIG/chromium/NativeMessagingHosts"
        echo "chromium|$CONFIG/google-chrome|$CONFIG/google-chrome/NativeMessagingHosts"
    fi
}

install() {
    src="$1"
    [ -x "$src" ] || { echo "sense-nmh not found at $src: build it first" >&2; exit 1; }
    mkdir -p "$BIN_DIR"
    cp "$src" "$BIN_DIR/sense-nmh.new" && mv "$BIN_DIR/sense-nmh.new" "$BIN_DIR/sense-nmh"
    bin="$BIN_DIR/sense-nmh"
    cid="$(chromium_id)"
    targets | while IFS='|' read -r kind home dir; do
        if [ ! -d "$home" ]; then
            echo "skipped   $home does not exist (browser not installed or never started)"
            continue
        fi
        if [ "$kind" = "firefox" ]; then
            allow="\"allowed_extensions\": [\"$FIREFOX_ID\"]"
        else
            allow="\"allowed_origins\": [\"chrome-extension://$cid/\"]"
        fi
        mkdir -p "$dir"
        cat > "$dir/$HOST.json" << EOF
{
  "name": "$HOST",
  "description": "Sense: bridge between the browser extension and the local Sense service",
  "path": "$bin",
  "type": "stdio",
  $allow
}
EOF
        echo "installed $dir/$HOST.json"
    done
    echo "bridge    $bin"
    echo "Chromium extension id: $cid. Now load the extension from $HERE (see spec/extensions.md)."
}

uninstall() {
    targets | while IFS='|' read -r _ _ dir; do
        if [ -f "$dir/$HOST.json" ]; then
            rm -f "$dir/$HOST.json"
            echo "removed   $dir/$HOST.json"
        fi
    done
    if [ -f "$BIN_DIR/sense-nmh" ]; then
        rm -f "$BIN_DIR/sense-nmh"
        rmdir "$BIN_DIR" 2> /dev/null || true
        echo "removed   $BIN_DIR/sense-nmh"
    fi
    echo "Remove the extension itself from the browser's extension page."
}

case "${1:-}" in
    install) install "${2:-}" ;;
    uninstall) uninstall ;;
    *) echo "usage: $0 install PATH/TO/sense-nmh | uninstall" >&2; exit 2 ;;
esac
