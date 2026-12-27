"""Consent before anything is sent to the AI service.

WHY. The FreeCAD Addon Index rules for AI addons (Addon-Academy PR #61):
before any request reaches a remote AI service the addon asks for consent
INSIDE FreeCAD — a README notice is not enough — and the request names the
service and EVERY kind of data sent, including what is sent automatically.
Consent is asked again when the service or the kinds of data change.

HOW. Consent is stored as a SIGNATURE of the exact text the user agreed to
(service + data kinds). Change either and the stored signature no longer
matches, so the question comes back by itself — nobody has to remember to
bump a version number.

TWO DOORS, ONE RULE. The panel asks (ui/dock.py) and the transport refuses
to start claude.exe without it (transport.KaliciTransport.tur_gonder). The
second check is what makes this a guarantee: an automatic turn (code ran ->
results go back) also goes through the transport, and so would any future
path we forget to wire to the dialog.

No Qt here: the logic is tested headless (tests/test_yukleme_fc.py).
"""

from __future__ import annotations

import hashlib

from . import config

SERVIS = "Anthropic, through the Claude Code CLI installed on this computer"
CODEX_SERVIS = "OpenAI, through the Codex CLI installed on this computer"
HERMES_SERVIS = ("your configured inference provider, through the Hermes Agent "
                 "CLI installed on this computer")
AGY_SERVIS = ("Google Antigravity, through the Antigravity CLI (agy) "
              "installed on this computer")

_CONSENT_ANAHTAR = {
    "claude": "Consent",
    "codex": "CodexConsent",
    "hermes": "HermesConsent",
    "antigravity": "AgyConsent",
}
_SERVISLER = {
    "claude": SERVIS,
    "codex": CODEX_SERVIS,
    "hermes": HERMES_SERVIS,
    "antigravity": AGY_SERVIS,
}
_SAGLAYICI_AD = {
    "claude": "Anthropic",
    "codex": "OpenAI",
    "hermes": "your Hermes inference provider",
    "antigravity": "Google",
}


def _anahtar():
    return _CONSENT_ANAHTAR[config.saglayici()]


def _servis():
    return _SERVISLER[config.saglayici()]

# EVERY kind of data that leaves the machine. Derived from the code, not from
# memory: conversation.gonder (request + attachments + belge_metni), gorunum
# (screenshots) and the automatic turn after a run (output, errors,
# verification). If a new kind is sent, it MUST be added here — that also
# changes the signature and asks the user again.
VERI_TURLERI = (
    "your messages to the assistant",
    "images and text files you attach to a message, including files whose "
    "path you write in it (shown above the message box before sending)",
    "a text description of the open document: its name and file path, "
    "object names, labels and types, sizes, positions and selected objects",
    "screenshots of the 3D view, when the assistant checks its work visually",
    "after you run code: its printed output, error messages and tracebacks, "
    "and the results of KediCAD's geometry checks",
    "the earlier messages of the same chat (the conversation continues)",
)

# What is NOT sent — said plainly, because it is the user's next question.
GONDERILMEYENLER = (
    "any other file on your disk (the assistant has no file access)",
    "anything while the panel is closed or before you agree",
)


def imza() -> str:
    """Short hash of the exact service + data kinds the user agrees to."""
    metin = _servis() + "\n" + "\n".join(VERI_TURLERI)
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()[:16]


def verildi_mi() -> bool:
    return config.metin(_anahtar()) == imza()


def ver() -> None:
    config.yaz(_anahtar(), imza())


def geri_al() -> None:
    for anahtar in _CONSENT_ANAHTAR.values():
        config.yaz(anahtar, "")


def herhangi_biri_verildi_mi() -> bool:
    return any(config.metin(anahtar) for anahtar in _CONSENT_ANAHTAR.values())


def soru_metni() -> str:
    """The text of the consent dialog (plain text, also used in tests)."""
    s = config.saglayici()
    provider = _SAGLAYICI_AD[s]
    satirlar = [
        "KediCAD sends your requests to an AI service so it can answer them.",
        "",
        "Service: " + _servis() + ".",
        "",
        "What is sent:",
    ]
    satirlar += ["  • " + t for t in VERI_TURLERI]
    satirlar += ["", "What is not sent:"]
    satirlar += ["  • " + t for t in GONDERILMEYENLER]
    if s == "codex":
        satirlar += ["  • your personal Codex instructions and settings",
                     "",
                     "KediCAD has its own Codex sign-in. The first message opens "
                     "the sign-in page in your browser, once."]
    elif s == "hermes":
        satirlar += ["  • your personal Hermes rules, memory and skills "
                     "(ignored via --ignore-rules; tools disabled)"]
    elif s == "antigravity":
        satirlar += ["  • local tool execution, file access or shell commands "
                     "(denied in strict permission mode)"]
    satirlar += [
        "",
        "Code the assistant writes runs only when you press Run, or by itself "
        "while you have Full-auto turned on, with your full permissions. "
        "Documents can contain hidden instructions written by someone else, "
        "so read the code before you run it and do not use Full-auto on "
        "documents you do not trust.",
        "",
        f"{provider}'s privacy policy applies to this data. You can withdraw "
        "consent at any time from the KediCAD menu.",
        "",
        f"Allow KediCAD to send this data to {provider}?",
    ]
    return "\n".join(satirlar)


REDDEDILDI = ("Nothing was sent. KediCAD needs your consent before it can "
              "send a request to this provider. It will ask again with your next "
              "message.")
