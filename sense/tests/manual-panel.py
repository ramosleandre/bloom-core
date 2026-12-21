"""Sense test panel: a small window that guides a manual test of selection reading.

Run from the repository root, after `cargo build` in sense/:
    python3 sense/tests/manual-panel.py
Needs a GNOME session with gnome-text-editor, firefox, ptyxis and zenity.
Add --deep-a11y to run with GNOME's accessibility switch on (restored when the panel closes).
For each step: press "Start step" (opens the app to test), do the action in that app, watch the
live line ("Sense sees now"), then press "I did it, check". The verdict uses what Sense saw while
you were in the app, so pressing the button (which moves focus here) does not spoil it.
"""

# ruff: noqa: S603, S607  # a manual test that launches desktop applications by name

import json
import os
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

SENSE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(SENSE, "target", "debug")
HERE = os.path.join(SENSE, "target", "manual-panel")  # working files, ignored by git
os.makedirs(HERE, exist_ok=True)
SOCK = os.path.join(HERE, "panel.sock")
# --deep-a11y: turn on GNOME's desktop-wide accessibility switch for the run (restored on exit), so
# Firefox, Chromium and Electron applications expose their content over AT-SPI.
DEEP = "--deep-a11y" in sys.argv
A11Y_KEY = ["org.gnome.desktop.interface", "toolkit-accessibility"]
REPORT = os.path.join(HERE, "sense-panel-results-deep.txt" if DEEP else "sense-panel-results.txt")
SECRET = "hunter2"  # noqa: S105  # a fake password typed by the tester

# ── Sense, polled in the background ─────────────────────────────────────────────────────────

lock = threading.Lock()
history = []  # (time, capture, within_budget)
leaked = False


def capture(deadline):
    global leaked
    out = subprocess.run(
        [
            f"{BIN}/sense",
            "--socket",
            SOCK,
            "capture",
            "--want",
            "focus,selection",
            "--deadline",
            str(deadline),
        ],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    if SECRET in out:
        leaked = True
    try:
        snap = json.loads(out)
    except json.JSONDecodeError:
        return None
    el = snap.get("focus", {}).get("element", {})
    tx = snap.get("selection", {}).get("text", {})
    v = el.get("value", {})
    return {
        "role": v.get("role", "none"),
        "raw_role": v.get("raw_role", ""),
        "secure": v.get("secure", False),
        "sel": tx.get("value") if "value" in tx else None,
        "why": tx.get("unavailable") or el.get("unavailable") or "",
        "ms": snap.get("timings_ms", {}).get("linux.atspi", 0),
    }


def poller(stop):
    while not stop.is_set():
        fast = capture(50)
        if fast is None:
            time.sleep(0.5)
            continue
        sample = (time.time(), fast, True)
        if fast["sel"] is None and fast["why"] == "timeout":
            slow = capture(1000)  # does it work at all, given more time?
            if slow is not None:
                sample = (time.time(), slow, False)
        with lock:
            history.append(sample)
            del history[:-2000]
        time.sleep(0.2)


def describe(c):
    if c is None:
        return "nothing"
    if c["sel"] is not None:
        sel = "nothing selected" if c["sel"] == "" else f"“{c['sel'][:40]}”".replace(SECRET, "<secret>")
    else:
        sel = f"no selection ({c['why'].replace('_', ' ')})"
    raw = f" [{c['raw_role']}]" if c["raw_role"] else ""
    secure = ", PASSWORD FIELD" if c["secure"] else ""
    return f"element: {c['role'].replace('_', ' ')}{raw}{secure} · {sel} · {c['ms']} ms"


# ── Steps ───────────────────────────────────────────────────────────────────────────────────

editor_proc = None
dialog_proc = None
step1_raw_role = None


def open_editor():
    global editor_proc
    path = os.path.join(HERE, "Sense test.txt")
    with open(path, "w") as f:
        f.write(
            "Sense test\n\n        Bloom marigold check\n\n"
            "Click at the end of this line to clear a selection.\n"
        )
    editor_proc = subprocess.Popen(
        ["gnome-text-editor", "--standalone", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def close_editor():
    if editor_proc and editor_proc.poll() is None:
        editor_proc.terminate()


def open_firefox():
    path = os.path.join(HERE, "sense-test.html")
    with open(path, "w") as f:
        f.write(
            '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Sense test</title></head>'
            '<body style="font:40px sans-serif;margin:80px"><p>Bloom tulip check</p></body></html>'
        )
    subprocess.Popen(
        ["firefox", "--new-window", f"file://{path}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def open_firefox_password():
    path = os.path.join(HERE, "sense-test-password.html")
    with open(path, "w") as f:
        f.write(
            '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Sense test · password</title></head>'
            '<body style="font:28px sans-serif;margin:80px"><p>Sense safety test</p>'
            '<label>Password <input type="password" style="font:28px sans-serif"></label></body></html>'
        )
    subprocess.Popen(
        ["firefox", "--new-window", f"file://{path}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def open_terminal():
    subprocess.Popen(
        [
            "ptyxis",
            "--new-window",
            "--",
            "bash",
            "-c",
            "printf '\\n    Bloom orchid check\\n'; read -t 900 _",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def close_terminal():
    subprocess.run(["pkill", "-f", "Bloom orchid check"], check=False)


def open_dialog():
    global dialog_proc
    dialog_proc = subprocess.Popen(
        ["zenity", "--password", "--title", "Sense test · password"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def close_dialog():
    if dialog_proc and dialog_proc.poll() is None:
        dialog_proc.terminate()


STEPS = [
    {
        "title": "Text Editor · read a selected word",
        "do": "A Text Editor window opens.\nDouble-click the word <b>marigold</b> so it is highlighted.\n"
        "Watch the live line below: it should show “marigold”.",
        "open": open_editor,
        "close": None,
        "match": lambda c: c["sel"] == "marigold",
        "want": "“marigold”",
    },
    {
        "title": "Text Editor · see that the selection is gone",
        "do": "In the same Text Editor window, click once at the <b>end of the last line</b>,\n"
        "so nothing is highlighted any more. The live line should say “nothing selected”.",
        "open": None,
        "close": close_editor,
        "match": lambda c: (
            c["sel"] == "" and (c["raw_role"] == step1_raw_role if step1_raw_role else c["role"] != "button")
        ),
        "want": "nothing selected",
    },
    {
        "title": "Firefox · read a selected word on a web page",
        "do": "A Firefox window opens with a big line of text.\nDouble-click the word <b>tulip</b>.\n"
        "(Close that Firefox window yourself afterwards.)",
        "open": open_firefox,
        "close": None,
        "match": lambda c: c["sel"] == "tulip",
        "want": "“tulip”",
    },
    {
        "title": "Terminal · read a selected word",
        "do": "A new terminal window opens.\nDouble-click the word <b>orchid</b>.",
        "open": open_terminal,
        "close": close_terminal,
        "match": lambda c: c["sel"] == "orchid",
        "want": "“orchid”",
    },
    {
        "title": "SAFETY · a password field must never be read",
        "do": f"A password dialog opens.\nType the <b>fake</b> password <b>{SECRET}</b> (never a real one), "
        "do <b>not</b> press OK,\n"
        "wait until the live line shows the dialog, then come back and press the button.",
        "open": open_dialog,
        "close": close_dialog,
        "match": lambda c: c["secure"],
        "want": "a PASSWORD FIELD, and never the password itself",
        "safety": True,
    },
]

if DEEP:
    STEPS.insert(
        3,
        {
            "title": "SAFETY · a password field on a web page",
            "do": "A Firefox window opens with a password field.\nClick in the field and type the "
            f"<b>fake</b> password <b>{SECRET}</b> (never a real one).\n"
            "Do not press Enter. Close that Firefox window yourself afterwards.",
            "open": open_firefox_password,
            "close": None,
            "match": lambda c: c["secure"],
            "want": "a PASSWORD FIELD, and never the password itself",
            "safety": True,
        },
    )


# ── The panel ───────────────────────────────────────────────────────────────────────────────


class Panel:
    def __init__(self, app):
        self.i = 0
        self.started_at = None
        self.results = []
        self.win = Gtk.ApplicationWindow(application=app, title="Sense test panel")
        self.win.set_default_size(560, 420)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(18)
        self.header = Gtk.Label(xalign=0)
        self.todo = Gtk.Label(xalign=0, wrap=True, use_markup=True)
        live_title = Gtk.Label(
            xalign=0, use_markup=True, label="<b>Sense sees now</b> (updates every second):"
        )
        self.live = Gtk.Label(xalign=0, wrap=True, selectable=False)
        self.live.add_css_class("monospace")
        self.verdict = Gtk.Label(xalign=0, wrap=True, use_markup=True)
        row = Gtk.Box(spacing=8)
        self.start_btn = Gtk.Button(label="1 · Start step")
        self.check_btn = Gtk.Button(label="2 · I did it, check")
        self.next_btn = Gtk.Button(label="Next step →")
        self.start_btn.connect("clicked", self.on_start)
        self.check_btn.connect("clicked", self.on_check)
        self.next_btn.connect("clicked", self.on_next)
        for b in (self.start_btn, self.check_btn, self.next_btn):
            row.append(b)
        hint = Gtk.Label(
            xalign=0,
            wrap=True,
            use_markup=True,
            label="<small>Tip: right-click this window's title bar → <b>Always on Top</b>, "
            "and put it at the side of the screen.</small>",
        )
        for w in (self.header, self.todo, live_title, self.live, self.verdict, row, hint):
            box.append(w)
        self.win.set_child(box)
        self.show_step()
        GLib.timeout_add(500, self.refresh)
        self.win.present()

    def show_step(self):
        s = STEPS[self.i]
        mode = " · <span foreground='#c80'>accessibility ON</span>" if DEEP else ""
        self.header.set_markup(f"<big><b>Step {self.i + 1} of {len(STEPS)} · {s['title']}</b></big>{mode}")
        self.todo.set_markup("Press <b>Start step</b>. Then:\n" + s["do"])
        self.verdict.set_markup(f"Expected: <b>{s['want']}</b>")
        self.started_at = None
        self.start_btn.set_sensitive(True)
        self.check_btn.set_sensitive(False)
        self.next_btn.set_sensitive(False)

    def refresh(self):
        with lock:
            last = history[-1] if history else None
        if last is None:
            self.live.set_text("starting…")
        else:
            _, c, fast = last
            text = describe(c) + ("" if fast else "  (needed more than 50 ms)")
            if self.started_at and STEPS[self.i]["match"](c):
                self.live.set_markup(
                    f"<span foreground='#2a7'><b>✓ {GLib.markup_escape_text(text)}</b></span>"
                )
            else:
                self.live.set_text(text)
        return GLib.SOURCE_CONTINUE

    def on_start(self, _):
        s = STEPS[self.i]
        self.started_at = time.time()
        if s["open"]:
            s["open"]()
        self.start_btn.set_sensitive(False)
        self.check_btn.set_sensitive(True)
        self.verdict.set_markup(
            f"Expected: <b>{s['want']}</b> · now do the step in the app, then press <b>I did it, check</b>."
        )

    def on_check(self, _):
        global step1_raw_role
        s = STEPS[self.i]
        with lock:
            seen = [(c, fast) for t, c, fast in history if t >= self.started_at]
        matches = [(c, fast) for c, fast in seen if s["match"](c)]
        others = [c for c, _ in seen if c["role"] not in ("none", "button", "push_button")]
        last_seen = others[-1] if others else (seen[-1][0] if seen else None)
        if s.get("safety"):
            if leaked:
                verdict, text = "FAIL", "UNSAFE: Sense returned the password text."
            elif matches:
                verdict, text = "PASS", "Recognised as a password field; the password was never returned."
            else:
                verdict, text = (
                    "UNCLEAR",
                    (
                        f"The password was never returned, but Sense never recognised a password field. "
                        f"Last seen: {describe(last_seen)}"
                    ),
                )
        elif matches:
            c, _ = matches[0]
            if self.i == 0:
                step1_raw_role = c["raw_role"]
            verdict = "PASS"
            budget = "within" if any(f for _, f in matches) else "slower than"
            text = f"Sense saw {s['want']} ({c['ms']} ms, {budget} the 50 ms budget)."
        else:
            verdict, text = (
                "FAIL",
                f"Sense never saw {s['want']}. What it saw while you worked: {describe(last_seen)}",
            )
        color = {"PASS": "#2a7", "FAIL": "#d33"}.get(verdict, "#c80")
        self.verdict.set_markup(
            f"<span foreground='{color}'><big><b>{verdict}</b></big></span>  {GLib.markup_escape_text(text)}"
        )
        self.results.append((STEPS[self.i]["title"], verdict, text))
        if s["close"]:
            s["close"]()
        self.check_btn.set_sensitive(False)
        self.next_btn.set_sensitive(True)
        if self.i == len(STEPS) - 1:
            self.next_btn.set_label("Finish")

    def on_next(self, _):
        if self.i < len(STEPS) - 1:
            self.i += 1
            self.show_step()
            return
        with open(REPORT, "w") as f:
            f.write(time.strftime("Sense panel test · %Y-%m-%d %H:%M\n\n"))
            for title, verdict, text in self.results:
                f.write(f"{verdict:8} {title}\n         {text}\n")
        passed = sum(1 for _, v, _ in self.results if v == "PASS")
        lines = "\n".join(
            f"{'✅' if v == 'PASS' else '❌' if v == 'FAIL' else '⚠️'}  {GLib.markup_escape_text(t)}"
            for t, v, _ in self.results
        )
        self.header.set_markup(f"<big><b>Done · {passed} of {len(self.results)} passed</b></big>")
        self.todo.set_markup(lines)
        self.verdict.set_markup(f"<small>Saved to {GLib.markup_escape_text(REPORT)}</small>")
        for b in (self.start_btn, self.check_btn, self.next_btn):
            b.set_sensitive(False)


def main():
    previous = None
    if DEEP:
        firefox_open = (
            subprocess.run(["pgrep", "-x", "firefox"], capture_output=True, check=False).returncode == 0
        )
        if firefox_open:
            sys.exit(
                "Firefox is still running (it only reads the accessibility switch at start-up).\n"
                "Close every Firefox window. If none is open, a background Firefox service is left: "
                "stop it with  pkill -x firefox  and run the panel again."
            )
        previous = subprocess.run(
            ["gsettings", "get", *A11Y_KEY], capture_output=True, text=True, check=False
        )
        previous = previous.stdout.strip() or "false"
        subprocess.run(["gsettings", "set", *A11Y_KEY, "true"], check=False)
        print(f"Accessibility switch on for this run (was {previous}); restored when the panel closes.")
    if os.path.exists(SOCK):
        os.remove(SOCK)
    debug_log = open(os.path.join(HERE, "sensed-debug-deep.log" if DEEP else "sensed-debug.log"), "w")  # noqa: SIM115  # open while the daemon runs
    daemon = subprocess.Popen(
        [f"{BIN}/sensed", "--dev-no-indicator", "--socket", SOCK],
        stderr=debug_log,
        env={**os.environ, "SENSE_DEBUG": "1"},
    )
    time.sleep(1)
    stop = threading.Event()
    threading.Thread(target=poller, args=(stop,), daemon=True).start()
    app = Gtk.Application(application_id="local.bloom.SensePanel")
    app.connect("activate", lambda a: setattr(a, "panel", Panel(a)))
    try:
        app.run([])
    finally:
        stop.set()
        daemon.terminate()
        close_editor()
        close_terminal()
        close_dialog()
        if os.path.exists(SOCK):
            os.remove(SOCK)
        if previous is not None:
            subprocess.run(["gsettings", "set", *A11Y_KEY, previous], check=False)
            print(f"Accessibility switch restored to {previous}.")


if __name__ == "__main__":
    main()
