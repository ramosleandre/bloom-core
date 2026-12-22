"""Short-term memory: what the user chose, where, and the last text prepared on a page.

One local SQLite file. Kept: the app, the site, the window title, the kind of text, the action and
a short excerpt of what Bloom wrote. Never kept: the captured text, the full address, a secret.
"""

from __future__ import annotations

import os
import re
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

from bloom.context.privacy import clean_rule, redact, site_of
from bloom.core.contracts import Observation

EXCERPT = 300
PREFERENCES = 600
ENTRY = """CREATE TABLE IF NOT EXISTS entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, app TEXT NOT NULL, site TEXT NOT NULL,
    page TEXT NOT NULL, title TEXT NOT NULL, kind TEXT NOT NULL, action_id TEXT NOT NULL,
    excerpt TEXT NOT NULL)"""
SETTING = "CREATE TABLE IF NOT EXISTS setting (name TEXT PRIMARY KEY, value TEXT NOT NULL)"


class Entry(NamedTuple):
    id: int
    at: datetime
    app: str
    site: str
    title: str
    kind: str
    action_id: str
    excerpt: str


# An identifier (2 digits, a code, a very long word) or a title in the address ("how-plants-grow").
NAMED = re.compile(r"\d{2}|(?=[a-z]*\d)\w{8}|\w{20}|\w+[-_]\w+[-_]\w+", re.IGNORECASE)


def page_of(obs: Observation) -> str:
    """A fingerprint of the document, or "" when its address does not name it for sure.

    Many sites keep one address for every conversation (web.whatsapp.com): recalling a reply there
    could bring one person's words into another person's thread.
    """
    try:
        url = urlsplit(obs.url or "")
    except ValueError:
        return ""
    if not url.hostname or not NAMED.search(f"{url.path} {url.query} {url.fragment}"):
        return ""
    return sha256(f"{obs.app_bundle_id}\n{obs.url}".encode()).hexdigest()


class Recall(NamedTuple):
    """What the memory has to say about the current screen. Empty strings when nothing."""

    preferences: str = ""
    habits: str = ""
    page: str = ""
    usual: str = ""  # the action to propose first, when there is a clear habit


class Memory:
    def __init__(self, path: Path, *, keep: int = 200, days: int = 30) -> None:
        self.path, self.keep, self.days = path, keep, days

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Created by us first, so that no other user of the machine can read it.
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.execute("PRAGMA secure_delete = ON")  # forgetting overwrites the bytes on disk
            db.execute(ENTRY)
            db.execute(SETTING)
            self._prune(db)  # also while memory is paused: nothing outlives its days
            yield db

    def _prune(self, db: sqlite3.Connection) -> None:
        db.execute(
            "DELETE FROM entry WHERE at < ? OR id NOT IN (SELECT id FROM entry ORDER BY id DESC LIMIT ?)",
            (self._oldest(), self.keep),
        )

    def _oldest(self) -> str:
        return (datetime.now(UTC) - timedelta(days=self.days)).isoformat()

    # ── Settings: chosen by the user ──

    @property
    def enabled(self) -> bool:
        with self._open() as db:
            return _setting(db, "enabled") != "no"

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._set("enabled", "yes" if value else "no")

    @property
    def preferences(self) -> str:
        with self._open() as db:
            return _setting(db, "preferences")

    @preferences.setter
    def preferences(self, value: str) -> None:
        self._set("preferences", redact(value.strip()[:PREFERENCES]))

    @property
    def excluded(self) -> list[str]:
        with self._open() as db:
            return _setting(db, "excluded").splitlines()

    @excluded.setter
    def excluded(self, rules: list[str]) -> None:
        cleaned = {clean_rule(rule) for rule in rules}
        self._set("excluded", "\n".join(sorted(rule for rule in cleaned if rule)[:100]))

    def _set(self, name: str, value: str) -> None:
        with self._open() as db:
            db.execute("INSERT OR REPLACE INTO setting VALUES (?, ?)", (name, value))

    # ── Entries: what happened ──

    def remember(
        self, obs: Observation, *, action_id: str, kind: str = "", excerpt: str = "", private: bool = False
    ) -> None:
        """`private` keeps the app and the action only: no site, no title, no text."""
        entry = (
            datetime.now(UTC).isoformat(),
            obs.app_bundle_id[:100],
            "" if private else site_of(obs.url)[:100],
            "" if private else page_of(obs),
            "" if private else redact(obs.window_title or "")[:200],  # cut after: a cut secret is unseen
            kind,
            action_id,
            "" if private else _shorten(redact(excerpt)),
        )
        with self._open() as db:
            if _setting(db, "enabled") == "no":
                return
            db.execute(
                "INSERT INTO entry (at, app, site, page, title, kind, action_id, excerpt)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                entry,
            )
            self._prune(db)

    def inspect(self, limit: int | None = None) -> list[Entry]:
        """What the user can see, most recent first: by default, everything that is kept."""
        with self._open() as db:
            rows = db.execute(
                "SELECT id, at, app, site, title, kind, action_id, excerpt FROM entry"
                " WHERE at >= ? ORDER BY id DESC LIMIT ?",
                (self._oldest(), limit or self.keep),
            ).fetchall()
        return [Entry(row[0], datetime.fromisoformat(row[1]), *row[2:]) for row in rows]

    def forget(self, entry_id: int | None = None) -> None:
        """One entry, or all of them. The user's settings stay."""
        with self._open() as db:
            if entry_id is None:
                db.execute("DELETE FROM entry")
            else:
                db.execute("DELETE FROM entry WHERE id = ?", (entry_id,))

    def recall(self, obs: Observation, kind: str = "") -> Recall:
        """The preferences, the usual choices in this place, and the last text written on this page.

        Another page's text is never returned: a hostile page can only leave traces for itself.
        """
        oldest, page = self._oldest(), page_of(obs)
        with self._open() as db:
            preferences = _setting(db, "preferences")
            if _setting(db, "enabled") == "no":
                return Recall(preferences)
            here = db.execute(
                "SELECT action_id, kind FROM entry WHERE at >= ? AND app = ? AND site = ?"
                " ORDER BY id DESC LIMIT 20",
                (oldest, obs.app_bundle_id[:100], site_of(obs.url)[:100]),
            ).fetchall()
            alike = db.execute(
                "SELECT action_id, kind FROM entry WHERE at >= ? AND kind = ? AND kind != ''"
                " ORDER BY id DESC LIMIT 20",
                (oldest, kind),
            ).fetchall()
            last = db.execute(
                "SELECT action_id, excerpt FROM entry WHERE at >= ? AND page = ? AND page != ''"
                " AND excerpt != '' ORDER BY id DESC LIMIT 1",
                (oldest, page),
            ).fetchone()
        habits = [
            f"{label}: "
            + ", ".join(f"{action} {n}" for action, n in Counter(a for a, _ in rows).most_common(3))
            for label, rows in (("Chosen here before", here), ("Chosen for this kind of text", alike))
            if rows
        ]
        return Recall(
            preferences,
            "\n".join(habits),
            f"Written earlier on this page ({last[0]}): {last[1]}" if last else "",
            # The same kind of text in this place first, then this place: the kind comes from a small
            # model and is often wrong. The same kind anywhere only for a place never seen.
            _habit([action for action, its_kind in here if its_kind == kind])
            or _habit([action for action, _ in here])
            or ("" if here else _habit([action for action, _ in alike])),
        )


def _habit(actions: list[str]) -> str:
    """The action chosen at least twice and more than half of the time, or ""."""
    action, times = Counter(actions).most_common(1)[0] if actions else ("", 0)
    return action if times >= 2 and times > len(actions) / 2 else ""


def _setting(db: sqlite3.Connection, name: str) -> str:
    row = db.execute("SELECT value FROM setting WHERE name = ?", (name,)).fetchone()
    return row[0] if row else ""


def _shorten(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT else text[: EXCERPT - 1].rsplit(" ", 1)[0] + "…"
