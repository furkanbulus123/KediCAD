"""FreeCAD commands (toolbar / menu entries)."""

from __future__ import annotations

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import log

IKON_DIZINI = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "resources", "icons")


def _ikon(ad: str) -> str:
    return os.path.join(IKON_DIZINI, ad)


class PaneliGoster:
    def GetResources(self):
        return {
            "Pixmap": _ikon("kedicad.svg"),
            "MenuText": "Open KediCAD panel",
            "ToolTip": "Opens the AI assistant panel",
            "Accel": "Ctrl+Shift+A",
        }

    def Activated(self):
        from .ui.dock import paneli_goster

        paneli_goster()

    def IsActive(self):
        return True


class SonAiDegisikliginiGeriAl:
    def GetResources(self):
        return {
            "Pixmap": _ikon("kedicad-undo.svg"),
            "MenuText": "Undo last AI change",
            "ToolTip": "Undoes the AI's last operation in one step",
        }

    def Activated(self):
        # If the panel is open, go through IT: it also clears the namespace
        # and notifies the chat. Stale bindings cause hard crashes
        # (see executor.namespace_temizle), so this matters.
        try:
            from PySide import QtWidgets

            from .ui.dock import NESNE_ADI

            mw = Gui.getMainWindow()
            dock = mw.findChild(QtWidgets.QDockWidget, NESNE_ADI)
            if dock is not None and dock.widget() is not None:
                dock.widget().geri_al()
                return
        except Exception as e:                                   # noqa: BLE001
            log.uyari(f"could not undo through the panel: {e}")

        # Panel closed: the plain path. Same rule — if the top of the stack
        # is not the AI's work, DO NOT TOUCH it. This used to say "undoing
        # anyway" and deleted the user's own last operation; with the
        # command named "Undo last AI change" that was a lie.
        doc = App.ActiveDocument
        if doc is None or not doc.UndoNames:
            log.uyari("nothing to undo")
            return
        ad = doc.UndoNames[0]
        if not ad.startswith("AI:"):
            log.uyari(f"the last operation is not the AI's ({ad}) — NOT undone. "
                      f"Use Ctrl+Z to undo your own change.")
            return
        doc.undo()
        doc.recompute()
        log.bilgi(f"undone: {ad}")

    def IsActive(self):
        doc = App.ActiveDocument
        return doc is not None and bool(doc.UndoNames)


class HerYerdeGoster:
    """Menu checkbox: keep the cat button in every workbench.

    Off by default (Addon Index rule: an addon's toolbars stay in its own
    workbench). Turning it on adds the button at once and on every later
    start; turning it off removes it at once.
    """

    def GetResources(self):
        from . import config

        return {
            "Pixmap": _ikon("kedicad.svg"),
            "MenuText": "Show KediCAD button in every workbench",
            "ToolTip": "Keeps the KediCAD cat button in the toolbar whatever "
                       "workbench is active",
            "Checkable": config.bayrak("ShowEverywhere"),
        }

    def Activated(self, checked=None):
        from . import config
        from .ui import ust_menu

        if checked is None:
            acik = not config.bayrak("ShowEverywhere")
        else:
            acik = bool(checked)
        config.yaz("ShowEverywhere", acik)
        if acik:
            ust_menu.yerlestir()
        else:
            ust_menu.kaldir()
        log.bilgi("cat button in every workbench: "
                  + ("on" if acik else "off"))

    def IsActive(self):
        return True


class IzniGeriAl:
    """Menu: withdraw the data-sharing consent (see izin.py).

    The Addon Index rules want consent asked inside FreeCAD; taking it back
    must be just as easy. After this nothing is sent until the user agrees
    again — the panel asks on the next message.
    """

    def GetResources(self):
        return {
            "Pixmap": _ikon("kedicad.svg"),
            "MenuText": "Withdraw data-sharing consent",
            "ToolTip": "Stop KediCAD from sending anything to either AI provider until "
                       "you agree again",
        }

    def Activated(self):
        from . import izin

        izin.geri_al()
        log.bilgi("data-sharing consent withdrawn: nothing will be sent "
                  "until you agree again")

    def IsActive(self):
        from . import config

        return bool(config.metin("Consent") or config.metin("CodexConsent"))


class Yedekler:
    def GetResources(self):
        return {
            "MenuText": "Backups...",
            "ToolTip": "Copies of your documents from before the first AI "
                       "change: open one, or open the folder",
        }

    def Activated(self):
        from .ui import yedek_penceresi

        yedek_penceresi.goster(Gui.getMainWindow())

    def IsActive(self):
        return True


KOMUTLAR = (
    ("KediCAD_ShowPanel", PaneliGoster()),
    ("KediCAD_UndoLastAIChange", SonAiDegisikliginiGeriAl()),
    ("KediCAD_ShowEverywhere", HerYerdeGoster()),
    ("KediCAD_WithdrawConsent", IzniGeriAl()),
    ("KediCAD_Backups", Yedekler()),
)

# What goes on the workbench's own toolbar (the setting lives in the menu).
ARAC_CUBUGU = ("KediCAD_ShowPanel", "KediCAD_UndoLastAIChange")


def kaydet() -> list[str]:
    for ad, nesne in KOMUTLAR:
        Gui.addCommand(ad, nesne)
    return [ad for ad, _ in KOMUTLAR]
