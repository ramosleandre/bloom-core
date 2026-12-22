"""Secrets are found by rule, look-alikes are left alone, private places are never read."""

from __future__ import annotations

import pytest

from bloom.context.privacy import clean_rule, exclusion, find_secrets, redact

SECRETS = [
    ("Pay with 4242 4242 4242 4242 12/26", "card number", "4242 4242 4242 4242"),
    ("amex 378282246310005.", "card number", "378282246310005"),
    ("Diners 3056 930902 5904", "card number", "3056 930902 5904"),
    ("JCB 3530111333300000", "card number", "3530111333300000"),
    ("IBAN : FR14 2004 1010 0505 0001 3M02 606 merci", "bank account", "FR14 2004 1010 0505 0001 3M02 606"),
    ("send it to DE89370400440532013000", "bank account", "DE89370400440532013000"),
    ("NIR 2 69 05 49 588 157 80", "social security number", "2 69 05 49 588 157 80"),
    ("export T=ghp_" + "a1B2" * 9, "key", "ghp_" + "a1B2" * 9),
    ("AKIAIOSFODNN7EXAMPLE", "key", "AKIAIOSFODNN7EXAMPLE"),
    ("postgres://bloom:hunter2@db.example/x", "key", "bloom:hunter2"),
    ("mot de passe : tournesol", "password", "tournesol"),
    ("The password is Sunny-42", "password", "Sunny-42"),
    ("Your verification code is 482 913.", "login code", "482 913"),
    ("482913 is your login code", "login code", "482913"),
    ("Enter 90317745 in the app to continue", "login code", "90317745"),
    ("POSTGRES_PASSWORD=tournesol", "password", "tournesol"),
    ("le mdp Tour_92! pour le wifi", "password", "Tour_92!"),
    ("The password is now Blue!77", "password", "Blue!77"),
    ("Passphrase: green tractor sings at noon.", "password", "green tractor sings at noon"),
    ("LLM_KEY: " + "a1B2" * 9, "key", "a1B2" * 9),
]


@pytest.mark.parametrize(("text", "kind", "value"), SECRETS)
def test_each_secret_is_found_and_hidden(text: str, kind: str, value: str) -> None:
    found = find_secrets(text)
    assert [(s.kind, text[s.start : s.end].rstrip(".")) for s in found] == [(kind, value)]
    assert value not in redact(text)
    assert f"[{kind}]" in redact(text)


@pytest.mark.parametrize(
    "text",
    [
        "Order 4242 4242 4242 4241 has shipped",  # fails the Luhn check
        "SIRET 732 829 320 00074, invoice 2026-11-0042",
        "ISBN 978-2-07-036822-8, call 01 23 45 67 89",
        "commit 771ba616313b358bd08b410c75e7937f6c104975",
        "The password is required. Forgot your password?",
        "password: ********",
        "API_KEY=<your-key-goes-right-here>",
        "Postal code 75011, error code 5032, the code of 2026",
        "Confirm the transfer of 1200 € before 12/03/2027",
        "Room 4021, floor 12, 15000 € before 2027",
        "FR76 is how a French IBAN starts",
    ],
)
def test_look_alikes_are_left_alone(text: str) -> None:
    assert redact(text) == text


def test_several_secrets_are_all_hidden() -> None:
    text = "mdp: abcd1234 puis IBAN FR1420041010050500013M02606 et carte 5555555555554444"
    assert redact(text) == "mdp: [password] puis IBAN [bank account] et carte [card number]"


def test_a_long_text_is_searched_quickly() -> None:
    import time

    start = time.perf_counter()
    find_secrets("password code 1234 login FR76 4242 " * 1400)
    assert time.perf_counter() - start < 1


@pytest.mark.parametrize(
    ("app", "url", "expected"),
    [
        ("org.keepassxc.KeePassXC", None, "keepassxc"),
        ("firefox", "https://vault.bitwarden.com/#/login", "bitwarden.com"),
        ("chromium", "https://www.mybank.example/accounts?id=3", "mybank.example"),
        ("chromium", "https://secure.mybank.example/", "mybank.example"),
        ("Signal", None, "signal"),
        ("chromium", "https://notmybank.example/", None),
        ("chromium", "http://[broken", None),
        ("signalizer", None, None),
    ],
)
def test_private_places(app: str, url: str | None, expected: str | None) -> None:
    assert exclusion(app, url, ["mybank.example", "signal"]) == expected


def test_a_rule_naming_a_browser_covers_the_extension_captures() -> None:
    assert exclusion("browser", "https://news.example/", ["firefox"]) == "firefox"
    assert exclusion("browser", "https://news.example/", ["signal"]) is None


@pytest.mark.parametrize(
    ("url", "title", "expected"),
    [
        ("https://vault.bitwarden.eu/#/vault", "Vaults | Bitwarden Web vault", "bitwarden.eu"),
        ("https://app.nordpass.com/", "NordPass", "nordpass.com"),
        ("https://pass.proton.me/u/0", "Proton Pass", "pass.proton.me"),
        (None, "Passwords \u2014 Mozilla Firefox", "password managers"),
        (None, "Google Password Manager", "password managers"),
        (None, "Vaults | Bitwarden Web vault", "password managers"),
        ("https://news.example/lastpass", "LastPass breach explained", None),  # the address says enough
        (None, "How to choose a strong password", None),
    ],
)
def test_password_managers_are_always_private(url: str | None, title: str, expected: str | None) -> None:
    assert exclusion("firefox", url, [], title) == expected


def test_a_pasted_address_becomes_a_site_rule() -> None:
    assert clean_rule(" https://www.MyBank.example/login?x=1 ") == "mybank.example"
    assert clean_rule("www.mybank.example/login") == "mybank.example"
    assert clean_rule("Signal") == "signal"
