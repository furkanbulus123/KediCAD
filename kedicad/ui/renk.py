"""Text colours of the panel: one set for light themes, one for dark.

Normal text (the AI's reply) has NO colour here, so it takes the theme's own.
Only text that means something by its colour gets a TONE. A widget stores the
name of its tone, not a colour; the panel's style sheet turns names into
colours. That way a theme switch only has to replace that one style sheet.
"""

from __future__ import annotations

from PySide import QtGui

# tone: (on a light background, on a dark background)
# All of them have a contrast of at least 4.5 on FreeCAD Light and Dark.
_TONLAR = {
    "user": ("#1a5fb4", "#7db4f5"),
    "uyari": ("#a05000", "#f0a860"),
    "tamam": ("#0a7a26", "#5fd17a"),
    "hata": ("#b00020", "#ff8088"),
    "soluk": ("#666666", "#a0a8b0"),
}


def koyu_mu(w) -> bool:
    """Is the theme dark? Read from the text colour, not the background.

    FreeCAD's themes are style sheets: the background of a transparent widget
    stays Qt's default light grey in the palette, while its text colour is the
    theme's (measured in FreeCAD Dark: Window #efefef, WindowText #ffffff).
    """
    return w.palette().color(QtGui.QPalette.WindowText).lightness() > 127


def renk(w, ton: str) -> str:
    return _TONLAR[ton][koyu_mu(w)]


def stil(w) -> str:
    """The style sheet that colours every tone inside `w`."""
    return "\n".join(f'*[ton="{ad}"] {{ color: {renk(w, ad)}; }}'
                     for ad in _TONLAR)


def ton_ver(w, ton: str) -> None:
    w.setProperty("ton", ton)
    # Qt does not look at a property again by itself.
    w.style().unpolish(w)
    w.style().polish(w)
