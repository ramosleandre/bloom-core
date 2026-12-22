"""What must not be kept, and where Bloom must not look. Plain rules, no model.

A model may later ask for more caution (see local.py), never for less.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import NamedTuple
from urllib.parse import urlsplit

GAP = "[ \u00a0\u202f.-]?"  # how people group digits
IBAN_LENGTHS = {
    "AT": 20, "BE": 16, "CH": 21, "DE": 22, "ES": 24, "FR": 27, "GB": 22,
    "IE": 22, "IT": 27, "LU": 20, "MC": 27, "NL": 18, "PL": 28, "PT": 25,
}  # fmt: skip


class Secret(NamedTuple):
    kind: str
    start: int
    end: int


def _digits(raw: str) -> str:
    return re.sub(r"\D", "", raw)


def _is_card(raw: str) -> bool:
    """Luhn check: most order or tracking numbers fail it."""
    doubled = [int(d) * (1 + i % 2) for i, d in enumerate(reversed(_digits(raw)))]
    return sum(d - 9 if d > 9 else d for d in doubled) % 10 == 0


def _is_iban(raw: str) -> bool:
    code = re.sub(r"[^0-9A-Z]", "", raw.upper())
    return int("".join(str(int(c, 36)) for c in code[4:] + code[:4])) % 97 == 1


def _is_french_ssn(raw: str) -> bool:
    code = re.sub(r"[^0-9AB]", "", raw.upper()).replace("2A", "19", 1).replace("2B", "18", 1)
    return len(code) == 15 and int(code[13:]) == 97 - int(code[:13]) % 97


def _is_given(raw: str) -> bool:
    """Something was filled in: not "********", "<your password>" or an empty field."""
    return bool(re.search(r"[^\W_]", raw)) and not re.match(
        r"[<\[{$]|your|votre|https?:|x{4}", raw, re.IGNORECASE
    )


def _looks_chosen(raw: str) -> bool:
    """After "the password is", a real password rather than the next word ("required", "wrong")."""
    chosen = re.search(r"\d|[^\w.,;:!?'\u2019)\"-]|[a-z][A-Z]", raw)
    return bool(chosen) and _is_given(raw)


def _looks_random(raw: str) -> bool:
    return bool(re.search(r"\d", raw) and re.search(r"[A-Za-z]", raw)) and _is_given(raw)


APOSTROPHE = "['\u2019]"
PASSWORD = (
    r"(?<![A-Za-z])(?:pass ?word|passwd|pass ?phrase|pass ?code|pwd|mot de passe|phrase secr[eè]te|mdp"
    rf"|pin(?: code)?|digicode|code (?:pin|secret|d{APOSTROPHE}acc[eè]s|d{APOSTROPHE}entr[eé]e|wi-?fi)"
    r"|(?:door|gate|wi-?fi|access) (?:code|key)|cl[eé] wi-?fi)(?![A-Za-z])"
)
QUOTE = "[\"'(`\u00ab\u201c\u2018]?[ \u00a0]?"
VALUE = '(?P<value>[^\\s"\u00bb\u201d]{4,64})'
# Said in a login message, or in a sentence that asks to type a number.
LOGIN = (
    r"(?:v[eé]rifi\w+|verify|usage unique|one[- ]time|otp|2fa|authentif\w+|authentic\w+|connexion|log ?in"
    r"|sign[- ]in|s[eé]curit[eéy]|confirm\w*|enter|type in|saisi\w+|entre[rz]|recopi\w+|sms|texto"
    r"|to (?:continue|release|approve)|pour (?:continuer|valider|autoriser)"
    r"|(?<!postal )(?<!zip )(?<!promo )(?<!error )(?<!exit )(?<!status )(?<!discount )"
    r"code(?! (?:postal|promo|client|erreur|barre|ape|naf|article|produit)))"
)
YEAR = r"(?!(?:19|20)\d\d(?!\d))"
SHORT_CODE = (
    rf"(?<![\w.,/#+-]){YEAR}(?P<value>\d{{3}}[ \u00a0-]\d{{3}}|\d{{4,8}})"
    r"(?![\w/€$£%]| ?(?:€|eur|usd|\$|£)|[.,-]\d)"  # an amount, a date, a longer number
)

# (kind, pattern, check). The group "value" is what gets hidden; the check removes look-alikes.
RULES: list[tuple[str, re.Pattern[str], Callable[[str], bool] | None]] = [
    (
        "key",
        re.compile(
            r"(?P<value>-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
            r"|\b(?:gh[pousr]_|github_pat_|glpat-|hf_|xox[abeoprs]-|AIza|(?:sk|pk|rk)[-_])[\w-]{16,}"
            r"|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"
            r"|\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{6,}"
            r"|(?<=://)[^\s/:@]{1,100}:[^\s/@]{1,100}(?=@))",
            re.DOTALL,
        ),
        None,
    ),
    (
        "bank account",
        re.compile(
            r"\b(?P<value>"
            + "|".join(rf"{c}\d\d(?:{GAP}[A-Z0-9]){{{n - 4}}}" for c, n in IBAN_LENGTHS.items())
            + r")\b",
            re.IGNORECASE,
        ),
        _is_iban,
    ),
    (
        "social security number",
        re.compile(
            rf"(?<!\d)(?P<value>[12]{GAP}\d\d{GAP}\d\d{GAP}(?:\d\d|2[AB]){GAP}\d{{3}}{GAP}\d{{3}}{GAP}\d\d)(?!\d)",
            re.IGNORECASE,
        ),
        _is_french_ssn,
    ),
    (
        "card number",
        re.compile(
            rf"(?<!\d)(?P<value>(?:4\d|5[1-5]|2[2-7]|6\d|35)\d\d(?:{GAP}\d{{4}}){{3}}"  # JCB: 35
            rf"|3[47]\d\d{GAP}\d{{6}}{GAP}\d{{5}}"  # American Express
            rf"|3(?:0[0-5]|[689]\d)\d{GAP}\d{{6}}{GAP}\d{{4}})(?!\d)"  # Diners Club
        ),
        _is_card,
    ),
    (
        "key",
        re.compile(
            r"(?:secret|token|api_?key|access_?key|_key|bearer|credential)s?[\"']?\s*[:=]?\s*[\"']?"
            r"(?P<value>[\w+/=.-]{16,200})",
            re.IGNORECASE,
        ),
        _looks_random,
    ),
    (
        "password",
        re.compile(r"(?:pass ?phrase|phrase secr[eè]te)[^\n:=]{0,20}[:=]\s*(?P<value>[^\n.]{4,100})", re.I),
        None,
    ),
    ("password", re.compile(rf"{PASSWORD}[^\n:=]{{0,40}}[:=]\s*{QUOTE}{VALUE}", re.IGNORECASE), _is_given),
    (
        "password",
        re.compile(
            rf"{PASSWORD}[^\n.:=]{{0,40}}?\b(?:is|est|c{APOSTROPHE}est|sera|will be|to|en)\s+"
            rf"(?:(?!not\b|pas\b)[a-zà-ÿ]{{1,12}}\s+){{0,2}}{QUOTE}{VALUE}",
            re.IGNORECASE,
        ),
        _looks_chosen,
    ),
    ("password", re.compile(rf"{PASSWORD}[ \u00a0\t\n]+{QUOTE}{VALUE}", re.IGNORECASE), _looks_chosen),
    ("login code", re.compile(rf"\b{LOGIN}\b[^\n]{{0,60}}?{SHORT_CODE}", re.IGNORECASE), None),
    ("login code", re.compile(rf"{SHORT_CODE}[^\n\d,;]{{0,40}}?\b{LOGIN}\b", re.IGNORECASE), None),
]


def find_secrets(text: str) -> list[Secret]:
    """Cards, bank accounts, social security numbers, keys, passwords and login codes, in order."""
    found: list[Secret] = []
    for kind, pattern, check in RULES:
        for match in pattern.finditer(text):
            start, end = match.span("value")
            overlaps = any(start < other.end and other.start < end for other in found)
            if not overlaps and (check is None or check(match["value"])):
                found.append(Secret(kind, start, end))
    return sorted(found, key=lambda secret: secret.start)


def redact(text: str) -> str:
    """The same text with each secret replaced by its kind, e.g. "[card number]"."""
    for secret in reversed(find_secrets(text)):
        text = f"{text[: secret.start]}[{secret.kind}]{text[secret.end :]}"
    return text


# Password managers: their whole purpose is to show secrets.
ALWAYS_EXCLUDED = (
    "1password", "bitwarden", "dashlane", "enpass", "keepass", "keepassxc", "keeper", "lastpass",
    "nordpass", "proton pass", "seahorse",
    "1password.ca", "1password.com", "1password.eu", "bitwarden.com", "bitwarden.eu", "dashlane.com",
    "keepersecurity.com", "keepersecurity.eu", "lastpass.com", "nordpass.com", "pass.proton.me",
    "passwords.google.com",
)  # fmt: skip
# A password manager's page captured without its address is recognized by its title.
PASSWORD_PAGE = re.compile(
    r"\b(?:1password|bitwarden|dashlane|enpass|keepass(?:xc)?|lastpass|nordpass|proton pass)\b"
    r"|password manager|^(?:passwords|logins (?:&|and) passwords)\b",
    re.IGNORECASE,
)
# The browser extension reports its captures as "browser": a rule naming a browser covers them.
BROWSERS = {"firefox", "chrome", "chromium", "google-chrome"}


def site_of(url: str | None) -> str:
    try:
        return (urlsplit(url or "").hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def clean_rule(raw: str) -> str:
    """What the user typed or pasted ("https://www.mybank.example/login") as an app or site name."""
    raw = raw.strip().lower()
    return (site_of(raw) if "://" in raw else raw.split("/")[0].removeprefix("www."))[:100]


def exclusion(app: str, url: str | None, rules: Iterable[str], title: str | None = None) -> str | None:
    """The rule that forbids this app or site, if any. A site rule covers its subdomains."""
    app, site = app.lower(), site_of(url)
    names = {app, *re.split(r"[^a-z0-9]+", app)} | (BROWSERS if app == "browser" else set())
    for rule in (*ALWAYS_EXCLUDED, *rules):
        if rule and (rule in names or site == rule or site.endswith("." + rule)):
            return rule
    if url is None and title and PASSWORD_PAGE.search(title):
        return "password managers"
    return None
