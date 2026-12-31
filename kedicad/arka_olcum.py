"""Measures in the background what the time limit left out.

FreeCAD's booleans run on the thread that draws the window: a ring gear and
its planets need a minute, and for that minute the program is frozen. The
time limits keep it short, so pairs were left "NOT RUN". Here those pairs go
to separate FreeCAD processes; the window stays free and the AI gets the
missing numbers together with the rest of the result.

Needs `freecadcmd` next to the running FreeCAD. Without it nothing changes:
the pairs stay NOT RUN, as they are already reported.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from PySide import QtCore

from . import config, log
from .execution import olcum

SURE_SINIRI = 90            # seconds, then the rest stays NOT RUN
AZAMI_ISLEM = 3
_YAZMA_BUTCESI = 3.0        # seconds, writing the shapes blocks the window
_AZAMI_SATIR = 10

# No console window, and below the priority of the FreeCAD the user works in.
_BAYRAK = 0x08000000 | 0x00004000


def freecadcmd() -> str:
    """The console program of THIS FreeCAD, "" if there is none."""
    import FreeCAD as App

    kok = App.getHomePath()
    for ad in ("freecadcmd.exe", "FreeCADCmd.exe", "freecadcmd", "FreeCADCmd"):
        yol = os.path.join(kok, "bin", ad)
        if os.path.isfile(yol):
            return yol
    return shutil.which("freecadcmd") or shutil.which("FreeCADCmd") or ""


class ArkaOlcum(QtCore.QObject):
    bitti = QtCore.Signal(object)       # {"toplam", "sonuclar", "sure_sn"}

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._islemler: list = []
        self._klasor: Path | None = None
        self._toplam = 0
        self._t0 = 0.0
        self._saat = QtCore.QTimer(self)
        self._saat.setSingleShot(True)
        self._saat.timeout.connect(self._topla)

    def calisiyor_mu(self) -> bool:
        return self._klasor is not None

    def basla(self, doc, ciftler) -> bool:
        """False: nothing was started, the pairs stay as reported."""
        self.durdur()
        try:
            return self._basla(doc, ciftler)
        except Exception as e:                                   # noqa: BLE001
            log.uyari(f"background measurement did not start: {e}")
            self.durdur()
            return False

    def _basla(self, doc, ciftler) -> bool:
        exe = freecadcmd()
        if not exe or doc is None or not ciftler:
            return False
        self._klasor = Path(tempfile.mkdtemp(prefix="olcum_",
                                             dir=str(config.gecici_dizini())))
        self._t0 = time.time()
        self._toplam = len(ciftler)
        yazilan: dict = {}
        hafiza: dict = {}
        isler = []
        for a, b in ciftler:
            for ad in (a, b):
                if ad in yazilan or time.time() - self._t0 > _YAZMA_BUTCESI:
                    continue
                o = doc.getObject(ad)
                s = olcum._dunya_sekli(o) if o is not None else None
                if s is None:
                    continue
                yol = self._klasor / f"{len(yazilan)}.bin"
                s.exportBinary(str(yol))
                hafiza[("sekil", id(o.Document), ad)] = s
                yazilan[ad] = str(yol)
            if a in yazilan and b in yazilan:
                isler.append((olcum._cift_bedeli(
                    doc.getObject(a), doc.getObject(b), hafiza), a, b))
        if not isler:
            self.durdur()
            return False
        # Dealt out from the slowest to the fastest, so all end together; each
        # process starts with its fast ones.
        isler.sort(reverse=True)
        n = min(AZAMI_ISLEM, max(1, (os.cpu_count() or 2) // 4), len(isler))
        for i in range(n):
            self._islem_ac(exe, i, [(a, b) for _, a, b in isler[i::n]][::-1],
                           yazilan)
        # Connected after all have started: one that fails at once must not
        # end the job while the others are still being opened.
        for p in self._islemler:
            p.finished.connect(self._biri_bitti)
            p.errorOccurred.connect(self._biri_bitti)
        QtCore.QTimer.singleShot(0, self._biri_bitti)
        self._saat.start(SURE_SINIRI * 1000)
        return True

    def _islem_ac(self, exe, i, ciftler, sekiller) -> None:
        is_dosyasi = self._klasor / f"is_{i}.json"
        adlar = {ad for c in ciftler for ad in c}
        is_dosyasi.write_text(json.dumps({
            "ciftler": ciftler, "sure": SURE_SINIRI,
            "sekiller": {ad: sekiller[ad] for ad in adlar},
            "sonuc": str(self._klasor / f"sonuc_{i}.jsonl")}),
            encoding="utf-8")
        ortam = QtCore.QProcessEnvironment.systemEnvironment()
        ortam.insert("KEDICAD_OLCUM_ISI", str(is_dosyasi))
        # Its own empty profile: the user's addons and settings stay out.
        profil = self._klasor / f"profil_{i}"
        profil.mkdir()
        ortam.insert("FREECAD_USER_HOME", str(profil))
        ortam.insert("KEDICAD_LOG_DIR", str(profil))
        p = QtCore.QProcess(self)
        p.setProcessEnvironment(ortam)
        p.setStandardInputFile(QtCore.QProcess.nullDevice())
        p.setStandardOutputFile(QtCore.QProcess.nullDevice())
        p.setStandardErrorFile(QtCore.QProcess.nullDevice())
        try:
            p.setCreateProcessArgumentsModifier(
                lambda a: setattr(a, "flags", a.flags | _BAYRAK))
        except Exception:                                        # noqa: BLE001
            pass                                                 # not Windows
        self._islemler.append(p)
        p.start(exe, [str(Path(olcum.__file__).with_name("olcum_iscisi.py"))])

    def _biri_bitti(self, *_) -> None:
        if self.calisiyor_mu() and all(
                p.state() == QtCore.QProcess.NotRunning for p in self._islemler):
            self._topla()

    def _topla(self) -> None:
        if not self.calisiyor_mu():
            return
        klasor = self._klasor
        self._oldur()
        sonuclar = []
        for yol in sorted(klasor.glob("sonuc_*.jsonl")):
            for satir in yol.read_text(encoding="utf-8").splitlines():
                try:
                    sonuclar.append(json.loads(satir))
                except ValueError:
                    pass                     # stopped in the middle of a line
        ozet = {"toplam": self._toplam, "sonuclar": sonuclar,
                "sure_sn": time.time() - self._t0}
        self.durdur()
        self.bitti.emit(ozet)

    def _oldur(self) -> None:
        self._saat.stop()
        islemler, self._islemler = self._islemler, []
        for p in islemler:
            p.blockSignals(True)
            if p.state() != QtCore.QProcess.NotRunning:
                p.kill()
                p.waitForFinished(2000)
            p.deleteLater()

    def durdur(self) -> None:
        """Stops without a result. Harmless when nothing runs."""
        self._oldur()
        klasor, self._klasor = self._klasor, None
        if klasor is not None:
            shutil.rmtree(klasor, ignore_errors=True)


def metin(ozet: dict) -> str:
    """The result for the AI and the panel."""
    s = ozet["sonuclar"]
    olculen = [d for d in s if not d["calismadi"]]
    gecen = sorted((d for d in olculen if d["gecis"]),
                   key=lambda d: (d["oran"], d["hacim"]), reverse=True)
    p = [f"check_overlap in the background, {ozet['sure_sn']:.0f} s: "
         f"{len(olculen)} of the {ozet['toplam']} pairs listed above as NOT "
         f"RUN (time limit) are measured now"]
    p += ["  " + d["satir"] for d in gecen[:_AZAMI_SATIR]]
    if len(gecen) > _AZAMI_SATIR:
        p.append(f"  ... and {len(gecen) - _AZAMI_SATIR} more intersecting "
                 f"pairs, all smaller")
    if olculen and not gecen:
        p.append("  none of them intersect")
    hatali = len(s) - len(olculen)
    if hatali:
        p.append(f"  NOT RUN: {hatali} pair(s) FreeCAD could not intersect")
    kalan = ozet["toplam"] - len(s)
    if kalan > 0:
        p.append(f"  NOT RUN: {kalan} pair(s), not finished")
    return "\n".join(p)
