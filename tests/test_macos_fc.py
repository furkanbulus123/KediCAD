"""macOS platform support tests (headless with FreeCAD + offscreen Qt).

    /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd tests/test_macos_fc.py
"""

import os
import subprocess
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["KEDICAD_LOG_DIR"] = os.path.join(KOK, "tests", "_gunlukler")

RAPOR = os.path.join(KOK, "tests", "_son_macos.txt")
open(RAPOR, "w", encoding="utf-8").close()

gecti = basarisiz = 0


def _yaz(m):
    try:
        print(m)
    except Exception:
        pass
    with open(RAPOR, "a", encoding="utf-8") as f:
        f.write(str(m) + "\n")


def kontrol(ad, kosul, ek=""):
    global gecti, basarisiz
    if kosul:
        gecti += 1
        _yaz("  OK   %s" % ad)
    else:
        basarisiz += 1
        _yaz("  HATA %s   %s" % (ad, str(ek)[:400]))


from PySide import QtCore, QtGui, QtWidgets

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["t"])

from kedicad.execution import islem
from kedicad.transport.process import ClaudeProcess
from kedicad.ui import dock as _dock

try:
    _yaz("--- 1) process environment (Unix/macOS PATH + DYLD)")
    os.environ["DYLD_LIBRARY_PATH"] = "/tmp/bad_dyld"
    os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = "/tmp/bad_dyld2"
    try:
        env = ClaudeProcess()._ortam()
        if os.name != "nt":
            kontrol("DYLD_LIBRARY_PATH stripped",
                    not env.contains("DYLD_LIBRARY_PATH"))
            kontrol("DYLD_FALLBACK_LIBRARY_PATH stripped",
                    not env.contains("DYLD_FALLBACK_LIBRARY_PATH"))
            path_parts = env.value("PATH", "").split(os.pathsep)
            for d in (os.path.join(os.path.expanduser("~"), ".local", "bin"),
                      "/opt/homebrew/bin", "/usr/local/bin",
                      os.path.join(os.path.expanduser("~"), ".npm-global", "bin")):
                kontrol(f"PATH contains {d}", d in path_parts, path_parts)
    finally:
        os.environ.pop("DYLD_LIBRARY_PATH", None)
        os.environ.pop("DYLD_FALLBACK_LIBRARY_PATH", None)

    _yaz("--- 2) macOS system font lookup")
    if sys.platform == "darwin":
        font_yolu = islem._font_bul()
        kontrol("system font found on macOS",
                bool(font_yolu) and os.path.isfile(font_yolu), font_yolu)
    else:
        kontrol("non-macOS font lookup returns str",
                isinstance(islem._font_bul(), str))

    _yaz("--- 3) macOS send shortcut & placeholder")
    panel = _dock.KediCADPanel()
    if sys.platform == "darwin":
        kontrol("placeholder shows Cmd+Enter on macOS",
                "⌘+Enter" in panel.giris.placeholderText(),
                panel.giris.placeholderText())
        sent = []
        panel.gonder = lambda: sent.append(True)
        for mod in (QtCore.Qt.ControlModifier, QtCore.Qt.MetaModifier):
            ev = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Return, mod)
            panel.eventFilter(panel.giris, ev)
        kontrol("both Cmd+Enter and Ctrl+Enter send on macOS",
                len(sent) == 2, sent)
    else:
        kontrol("placeholder shows Ctrl+Enter off macOS",
                "Ctrl+Enter" in panel.giris.placeholderText(),
                panel.giris.placeholderText())
    panel.close()

    _yaz("--- 4) install.sh syntax check")
    r = subprocess.run(["sh", "-n", os.path.join(KOK, "install.sh")],
                       capture_output=True, text=True)
    kontrol("install.sh passes sh -n", r.returncode == 0, r.stderr)

except Exception:
    kontrol("unexpected error", False, traceback.format_exc())

_yaz("")
_yaz("GECTI %d   BASARISIZ %d" % (gecti, basarisiz))
if basarisiz:
    sys.exit(1)
