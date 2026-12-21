"""The browser extension (`ext.browser`) in real browsers, headless, end to end.

Run from the repository root (or with `make -C sense browser-test`, which builds first):
    cargo build --manifest-path sense/Cargo.toml -p sensed -p sense-cli -p sense-nmh
    python3 sense/tests/browser-test.py [firefox] [chrome]

For each installed browser (Firefox, Google Chrome or Chromium; a missing one is skipped), in a
throwaway HOME, XDG_RUNTIME_DIR and profile, with no display and no D-Bus session:
- `sensed` on a private socket, cut off from the accessibility bus;
- `sense-nmh` registered for that HOME only, by `ext/browser/install.sh`;
- the unpacked extension, loaded through the browser's own automation channel (Firefox:
  Marionette, `Addon:Install` as a temporary add-on; Chrome: DevTools over a pipe,
  `Extensions.loadUnpacked`);
- local fixture pages served from memory on 127.0.0.1;
- `sense capture`, the reference client, checks what reaches the daemon.

Every process it starts carries a marker in its environment and is killed at the end, whatever
happens. It never touches the user's own profiles or windows. Standard library only.
"""

# ruff: noqa: S603  # a test runner that launches the browsers and the binaries it built

import contextlib
import http.server
import json
import os
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid

SENSE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.environ.get("SENSE_BIN", os.path.join(SENSE, "target", "debug"))
EXT = os.path.join(SENSE, "ext", "browser")
MARK = "SENSE_BROWSER_TEST_RUN"
RUN = uuid.uuid4().hex
# The deadline Bloom passes for a capture that includes the browser. Firefox's first read of a
# fresh page varies between about 50 and 100 ms, over the engine's 50 ms default; 150 ms failed
# one run in two. Raise it with SENSE_TEST_DEADLINE_MS on a slow machine.
DEADLINE_MS = int(os.environ.get("SENSE_TEST_DEADLINE_MS", "250"))

# ── Fixture pages ───────────────────────────────────────────────────────────────────────────

FIRST = "Photosynthesis uses sunlight to produce glucose."
SECRET = "hunter2"  # noqa: S105  # the fake password in the fixture's password field
PAGES = {
    "/article": f"""<!doctype html><meta charset="utf-8"><title>Article fixture</title>
<header><p>Site header</p></header>
<main><article>
<p id="first">Photosynthesis <strong>uses sunlight</strong> to produce <a href="#g">glucose</a>.</p>
<p>Plants release oxygen.</p>
</article></main>
<textarea id="notes">alpha beta gamma</textarea>
<input id="pw" type="password" value="{SECRET}">
<footer><p>Footer text</p></footer>""",
    "/mail": """<!doctype html><meta charset="utf-8"><title>Inbox - Mail fixture</title>
<nav><p>Inbox</p><p>Sent</p></nav>
<div role="main">
<h2>Invoice</h2>
<div class="a3s">Older message in the thread</div>
<div class="a3s">Hi Sam, the invoice is attached.</div>
<div class="a3s" style="display:none">A hidden draft</div>
</div>""",
    "/blocks": """<!doctype html><meta charset="utf-8"><title>Blocks fixture</title>
<nav><p>Navigation paragraph</p></nav>
<h1>Heading</h1><p>First paragraph.</p>
<ul><li>Item one <p>nested</p></li></ul>
<p style="display:none">Invisible paragraph</p>
<aside><p>Aside paragraph</p></aside>
<footer><p>Footer paragraph</p></footer>""",
    "/big": "<!doctype html><title>Big fixture</title><main>" + "<p>" + "word " * 30000 + "</p></main>",
    "/hint-none": """<!doctype html><meta name="desktop-context" content="none">
<title>Private fixture</title><main><p id="first">Confidential sentence.</p></main>""",
    "/hint-metadata": """<!doctype html><meta name="desktop-context" content="metadata">
<title>Metadata fixture</title><main><p id="first">Metadata only sentence.</p></main>""",
    "/other": """<!doctype html><title>Other fixture</title><main><p>The other tab.</p></main>""",
}


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path)
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write((body or "not found").encode())

    def log_message(self, *args):
        pass


# ── Processes: everything started here is marked, and killed at the end ────────────────────

started: list[subprocess.Popen] = []


def spawn(args, env, **kw):
    p = subprocess.Popen(
        args,
        env={**env, MARK: RUN},
        stdin=subprocess.DEVNULL,
        stdout=kw.pop("stdout", subprocess.DEVNULL),
        stderr=kw.pop("stderr", subprocess.DEVNULL),
        start_new_session=True,
        **kw,
    )
    started.append(p)
    return p


def marked_pids():
    """Processes of this user whose environment carries this run's marker."""
    pids = []
    needle = f"{MARK}={RUN}".encode()
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == os.getpid():
            continue
        with contextlib.suppress(OSError), open(f"/proc/{d}/environ", "rb") as f:
            if needle in f.read().split(b"\0"):
                pids.append(int(d))
    return pids


def kill_everything():
    for p in started:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(p.pid, signal.SIGKILL)
    for p in started:
        with contextlib.suppress(Exception):
            p.wait(timeout=5)
    # Helpers that left the process group (crash reporters, zygotes) still carry the marker.
    for _ in range(20):
        pids = marked_pids()
        if not pids:
            return []
        for pid in pids:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)
        time.sleep(0.1)
    return marked_pids()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ── Firefox, through Marionette ─────────────────────────────────────────────────────────────


class Firefox:
    name = "firefox"

    def __init__(self, binary, home, env):
        profile = os.path.join(home, "firefox-profile")
        os.makedirs(profile)
        port = free_port()
        prefs = {
            "marionette.port": port,
            "browser.shell.checkDefaultBrowser": False,
            "browser.startup.homepage_override.mstone": "ignore",
            "datareporting.policy.dataSubmissionEnabled": False,
            "toolkit.telemetry.reportingpolicy.firstRun": False,
            "app.update.enabled": False,
            "extensions.update.enabled": False,
            "extensions.originControls.grantByDefault": True,
            "browser.safebrowsing.malware.enabled": False,
            "browser.safebrowsing.phishing.enabled": False,
            "network.captive-portal-service.enabled": False,
            "network.connectivity-service.enabled": False,
        }
        with open(os.path.join(profile, "user.js"), "w") as f:
            for k, v in prefs.items():
                f.write(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n")
        self.proc = spawn(
            [binary, "--headless", "--marionette", "--no-remote", "--profile", profile, "about:blank"], env
        )
        self.sock = None
        for _ in range(300):
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=30)
                break
            except OSError:
                time.sleep(0.1)
        if self.sock is None:
            raise RuntimeError("Marionette did not start")
        self.buf = b""
        self.next_id = 0
        self._recv()  # the server's greeting
        self.call("WebDriver:NewSession", {"capabilities": {}})

    def _recv(self):
        while b":" not in self.buf:
            self.buf += self.sock.recv(65536)
        n, _, rest = self.buf.partition(b":")
        n = int(n)
        while len(rest) < n:
            rest += self.sock.recv(65536)
        self.buf = rest[n:]
        return json.loads(rest[:n])

    def call(self, command, params=None):
        self.next_id += 1
        body = json.dumps([0, self.next_id, command, params or {}]).encode()
        self.sock.sendall(str(len(body)).encode() + b":" + body)
        while True:
            msg = self._recv()
            if msg[0] == 1 and msg[1] == self.next_id:
                if msg[2]:
                    raise RuntimeError(f"{command}: {msg[2]}")
                return msg[3]

    def install(self, path):
        return self.call("Addon:Install", {"path": path, "temporary": True})["value"]

    def open(self, url):
        self.call("WebDriver:Navigate", {"url": url})

    def run(self, script):
        return self.call("WebDriver:ExecuteScript", {"script": script, "args": []}).get("value")

    def current(self):
        return self.call("WebDriver:GetWindowHandle")["value"]

    def new_tab(self, url):
        handle = self.call("WebDriver:NewWindow", {"type": "tab"})["handle"]
        self.switch(handle)
        self.open(url)
        return handle

    def switch(self, handle):
        self.call("WebDriver:SwitchToWindow", {"handle": handle, "focus": True})


# ── Chrome, through DevTools over a pipe ────────────────────────────────────────────────────

# Chrome reads DevTools commands on fd 3 and writes on fd 4: put the pipes there, then exec.
TRAMPOLINE = (
    "import os, sys\n"
    "r, w = int(sys.argv[1]), int(sys.argv[2])\n"
    "os.dup2(r, 3); os.dup2(w, 4)\n"
    "os.execv(sys.argv[3], sys.argv[3:])\n"
)


class Chrome:
    name = "chrome"

    def __init__(self, binary, home, env):
        # Not the default data directory (DevTools refuses that one, even in a throwaway HOME).
        # Chrome looks for native-messaging hosts inside the data directory: the installer
        # registered them in the default one, so they are copied over.
        data = os.path.join(home, "chrome-profile")
        shutil.copytree(
            os.path.join(home, ".config", "google-chrome", "NativeMessagingHosts"),
            os.path.join(data, "NativeMessagingHosts"),
        )
        to_chrome_r, self.to_chrome = os.pipe()
        self.from_chrome, from_chrome_w = os.pipe()
        args = [
            binary,
            "--headless=new",
            f"--user-data-dir={data}",
            "--remote-debugging-pipe",
            "--enable-unsafe-extension-debugging",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-sync",
            "--disable-component-update",
            "about:blank",
        ]
        self.proc = spawn(
            [sys.executable, "-c", TRAMPOLINE, str(to_chrome_r), str(from_chrome_w), *args],
            env,
            pass_fds=(to_chrome_r, from_chrome_w),
        )
        os.close(to_chrome_r)
        os.close(from_chrome_w)
        self.buf = b""
        self.next_id = 0
        self.session = None
        self.target = None
        targets = self.call("Target.getTargets")["targetInfos"]
        page = next(t for t in targets if t["type"] == "page")
        self._attach(page["targetId"])

    def call(self, method, params=None, session=None, timeout=30):
        self.next_id += 1
        msg = {"id": self.next_id, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        os.write(self.to_chrome, json.dumps(msg).encode() + b"\0")
        until = time.monotonic() + timeout
        while True:
            while b"\0" not in self.buf:
                left = until - time.monotonic()
                if left <= 0 or not select.select([self.from_chrome], [], [], left)[0]:
                    raise RuntimeError(f"{method}: no answer from Chrome")
                chunk = os.read(self.from_chrome, 1 << 20)
                if not chunk:
                    raise RuntimeError("Chrome closed its DevTools pipe")
                self.buf += chunk
            raw, _, self.buf = self.buf.partition(b"\0")
            reply = json.loads(raw)
            if reply.get("id") == self.next_id:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error']}")
                return reply.get("result", {})

    def _attach(self, target):
        self.target = target
        self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.call("Target.activateTarget", {"targetId": target})

    def install(self, path):
        return self.call("Extensions.loadUnpacked", {"path": path})["id"]

    def run(self, script):
        expression = f"(() => {{ {script} }})()"
        r = self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True}, self.session)
        if "exceptionDetails" in r:
            raise RuntimeError(str(r["exceptionDetails"]))
        return r["result"].get("value")

    def open(self, url):
        self.call("Page.navigate", {"url": url}, self.session)
        for _ in range(100):
            if (
                self.run("return location.href") == url
                and self.run("return document.readyState") == "complete"
            ):
                return
            time.sleep(0.05)
        raise RuntimeError(f"{url} did not load")

    def current(self):
        return self.target

    def new_tab(self, url):
        target = self.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self._attach(target)
        self.open(url)
        return target

    def switch(self, target):
        self._attach(target)


# ── The checks ──────────────────────────────────────────────────────────────────────────────

SELECT_FIRST = (
    "const r = document.createRange(); r.selectNodeContents(document.getElementById('first'));"
    "const s = getSelection(); s.removeAllRanges(); s.addRange(r);"
)
# From inside "Photosynthesis" to inside the link text "glucose", across <strong> and <a>.
SELECT_PARTIAL = (
    "const p = document.getElementById('first'); const r = document.createRange();"
    "r.setStart(p.firstChild, 5); r.setEnd(p.querySelector('a').firstChild, 4);"
    "const s = getSelection(); s.removeAllRanges(); s.addRange(r);"
)
CLEAR = "document.activeElement?.blur(); getSelection().removeAllRanges();"


def value(field):
    return field.get("value") if isinstance(field, dict) else None


def reason(field):
    return field.get("unavailable") if isinstance(field, dict) else None


class Run:
    def __init__(self, browser, sock, base):
        self.b, self.sock, self.base = browser, sock, base
        self.failures = 0
        self.timings = []

    def capture(self, content=False):
        args = [os.path.join(BIN, "sense"), "--socket", self.sock, "capture"]
        args += ["--want", "focus,selection,document,browser", "--deadline", str(DEADLINE_MS)]
        if content:
            args += ["--content", "document"]
        out = subprocess.run(args, capture_output=True, text=True, timeout=15, check=True).stdout
        snap = json.loads(out)
        if "ext.browser" in snap.get("timings_ms", {}):
            self.timings.append(snap["timings_ms"]["ext.browser"])
        return snap, out

    def check(self, name, ok, detail=""):
        print(f"  {'ok  ' if ok else 'FAIL'}  {self.b.name}: {name}" + ("" if ok else f"\n        {detail}"))
        if not ok:
            self.failures += 1

    def page(self, path, script=None):
        self.b.open(self.base + path)
        self.b.run(CLEAR)
        if script:
            self.b.run(script)
        time.sleep(0.1)

    def all(self):
        self.page("/article", SELECT_FIRST)
        snap, out = self.capture()
        sel = value(snap["selection"]["text"])
        self.check("exact selection", sel == FIRST, out)
        self.check("URL of the active tab", value(snap["document"]["url"]) == self.base + "/article", out)

        self.page("/article", SELECT_PARTIAL)
        snap, out = self.capture()
        sel = value(snap["selection"]["text"])
        self.check(
            "partial selection across inline formatting and a link",
            sel == "synthesis uses sunlight to produce gluc",
            out,
        )

        self.page(
            "/article", "const t = document.getElementById('notes'); t.focus(); t.setSelectionRange(6, 10);"
        )
        snap, out = self.capture()
        el = value(snap["focus"]["element"]) or {}
        self.check("selection in a textarea", value(snap["selection"]["text"]) == "beta", out)
        self.check(
            "textarea described as an editable text area",
            el.get("role") == "text_area" and el.get("editable") is True,
            out,
        )

        self.page("/article", "const p = document.getElementById('pw'); p.focus(); p.select();")
        snap, out = self.capture(content=True)
        el = value(snap["focus"]["element"]) or {}
        self.check(
            "password field reported secure",
            el.get("secure") is True and el.get("role") == "secure_text_field",
            out,
        )
        self.check(
            "password field not read (selection and page text excluded)",
            SECRET not in out
            and reason(snap["selection"]["text"]) == "excluded"
            and reason(snap["document"]["text"]) == "excluded",
            out,
        )

        self.page("/article")
        snap, out = self.capture()
        self.check(
            "page text not read unless asked",
            reason(snap["document"]["text"]) == "not_requested" and "Plants release" not in out,
            out,
        )

        snap, out = self.capture(content=True)
        text = value(snap["document"]["text"]) or ""
        self.check(
            "page text of an article, without header, footer or form fields",
            FIRST in text
            and "Plants release oxygen." in text
            and not any(s in text for s in ("Site header", "Footer text", "alpha", SECRET)),
            out,
        )
        self.check("nothing selected is reported as such", value(snap["selection"]["text"]) == "", out)
        self.check(
            "page text is content-class and labelled",
            (snap["document"]["text"] or {}).get("sensitivity") == "content"
            and (snap["document"]["text"] or {}).get("via") == "ext.browser",
            out,
        )

        self.page("/mail")
        snap, out = self.capture(content=True)
        self.check(
            "mail body: the last visible message of the thread",
            value(snap["document"]["text"]) == "Hi Sam, the invoice is attached.",
            out,
        )

        self.page("/blocks")
        snap, out = self.capture(content=True)
        self.check(
            "no article: visible blocks outside navigation, without duplicates",
            value(snap["document"]["text"]) == "Heading\nFirst paragraph.\nItem one\n\nnested",
            out,
        )

        self.page("/big")
        snap, out = self.capture(content=True)
        t = snap["document"]["text"] or {}
        self.check(
            "a long page is capped at 64 KiB and marked truncated",
            t.get("truncated") is True and len((t.get("value") or "").encode()) <= 64 * 1024,
            out[:400],
        )

        self.page("/hint-none", SELECT_FIRST)
        snap, out = self.capture(content=True)
        self.check(
            "hint none: excluded, no URL, no title, no content",
            snap["document"].get("excluded") == "provider_hint"
            and not any(s in out for s in ("Confidential", "/hint-none", "Private fixture")),
            out,
        )

        self.page("/hint-metadata", SELECT_FIRST)
        snap, out = self.capture(content=True)
        self.check(
            "hint metadata: URL and title only",
            value(snap["document"]["url"]) == self.base + "/hint-metadata"
            and value(snap["document"]["title"]) == "Metadata fixture"
            and reason(snap["selection"]["text"]) == "excluded"
            and reason(snap["document"]["text"]) == "excluded"
            and "Metadata only sentence" not in out,
            out,
        )

        self.page("/article", SELECT_FIRST)
        first = self.b.current()
        self.b.new_tab(self.base + "/other")
        time.sleep(0.2)
        snap, out = self.capture(content=True)
        self.check(
            "background tab not reported (its selection and text stay out)",
            value(snap["document"]["url"]) == self.base + "/other"
            and "Photosynthesis" not in out
            and value(snap["document"]["text"]) == "The other tab.",
            out,
        )
        self.b.switch(first)
        time.sleep(0.2)
        snap, out = self.capture()
        self.check(
            "back on the first tab, its selection again", value(snap["selection"]["text"]) == FIRST, out
        )


def browsers(wanted):
    found = []
    for name, cls, candidates in (
        ("firefox", Firefox, ["firefox"]),
        ("chrome", Chrome, ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]),
    ):
        if wanted and name not in wanted:
            continue
        binary = next((shutil.which(c) for c in candidates if shutil.which(c)), None)
        if binary:
            found.append((name, cls, binary))
        else:
            print(f"  skip  {name}: not installed")
    return found


def one_browser(name, cls, binary, base):
    home = tempfile.mkdtemp(prefix=f"sense-browser-test-{name}-")
    try:
        run = os.path.join(home, "run")
        os.makedirs(os.path.join(home, ".mozilla"))
        os.makedirs(os.path.join(home, ".config", "google-chrome"))
        os.makedirs(run, mode=0o700)
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": home,
            "XDG_RUNTIME_DIR": run,
            "XDG_CONFIG_HOME": os.path.join(home, ".config"),
            "XDG_DATA_HOME": os.path.join(home, ".local", "share"),
            "XDG_CACHE_HOME": os.path.join(home, ".cache"),
            # No display, no session bus: nothing reaches the user's desktop or accessibility bus.
            "DBUS_SESSION_BUS_ADDRESS": "disabled:",
            "MOZ_CRASHREPORTER_DISABLE": "1",
            "LANG": "C.UTF-8",
        }
        subprocess.run(
            [os.path.join(EXT, "install.sh"), "install", os.path.join(BIN, "sense-nmh")],
            env=env,
            check=True,
            capture_output=True,
        )
        sock = os.path.join(run, "sense", "sense.sock")
        spawn([os.path.join(BIN, "sensed"), "--dev-no-indicator", "--socket", sock], env)
        for _ in range(100):
            if os.path.exists(sock):
                break
            time.sleep(0.05)

        b = cls(binary, home, env)
        print(f"  ..    {name}: extension loaded as {b.install(EXT)}")
        for _ in range(200):
            caps = subprocess.run(
                [os.path.join(BIN, "sense"), "--socket", sock, "caps"],
                capture_output=True,
                text=True,
                check=False,
            ).stdout
            if '"ext.browser"' in caps:
                break
            time.sleep(0.1)
        else:
            print(f"  FAIL  {name}: the extension never connected to the daemon through sense-nmh")
            return 1
        r = Run(b, sock, base)
        r.all()
        if r.timings:
            print(f"  ..    {name}: extension read times {min(r.timings)} to {max(r.timings)} ms")
        return r.failures
    except Exception as e:
        print(f"  FAIL  {name}: {e}")
        return 1
    finally:
        left = kill_everything()
        if left:
            print(f"  FAIL  {name}: processes still running after cleanup: {left}")
        shutil.rmtree(home, ignore_errors=True)


def main():
    for b in ("sensed", "sense", "sense-nmh"):
        if not os.access(os.path.join(BIN, b), os.X_OK):
            print(f"{BIN}/{b} is missing: run cargo build in sense/ first")
            return 2
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: (kill_everything(), sys.exit(130)))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    failures = 0
    todo = browsers(set(sys.argv[1:]))
    try:
        for name, cls, binary in todo:
            failures += one_browser(name, cls, binary, base)
    finally:
        kill_everything()
        server.shutdown()
    print("browser tests:", "FAILED" if failures else ("passed" if todo else "no browser found"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
