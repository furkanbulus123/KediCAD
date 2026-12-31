"""Full-auto — kod kartlari kullanici Run'a basmadan, is bitene kadar kosuyor.

    "C:\\Program Files\\FreeCAD 1.1\\bin\\freecadcmd.exe" tests\\test_tam_oto_fc.py

Aga CIKMAZ. Panel, denetleyici, calistirici ve belge GERCEK; yalniz AI'in
cevaplari yazili bir listeden geliyor (`senaryo`). Asil soru iki yonlu:
zincir is bitene kadar kendi basina GIDIYOR mu, ve durmasi gereken yerde
DURUYOR mu.
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["KEDICAD_LOG_DIR"] = os.path.join(KOK, "tests", "_gunlukler")

RAPOR = os.path.join(KOK, "tests", "_son_tam_oto.txt")
with open(RAPOR, "w", encoding="utf-8") as _f:
    _f.write("")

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
        _yaz("  HATA %s   %s" % (ad, ek))


from PySide import QtCore, QtWidgets                             # noqa: E402

app = (QtWidgets.QApplication.instance()
       or QtWidgets.QApplication(sys.argv[:1]))

import FreeCAD as App                                            # noqa: E402

from kedicad import config, conversation as cv, izin             # noqa: E402
from kedicad.transport.transport import TurSonucu                # noqa: E402
from kedicad.ui import dock                                      # noqa: E402

# Ayarlar bellekte: kullanicinin izni ve secimleri degismesin.
_asil = (config.metin, config.yaz)
_ayar = {}
config.metin = lambda a: _ayar.get(a, _asil[0](a))
config.yaz = lambda a, d: _ayar.__setitem__(a, d)


def blok(govde, ad="adim"):
    return '```freecad-python title="%s"\n%s\n```\n' % (ad, govde)


def kutu(ad, ek=""):
    return blok('k = doc.addObject("Part::Box", "%s")\n%s' % (ad, ek), ad)


def bekle(ms):
    d = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, d.quit)
    d.exec()


class Sahne:
    """Panel + yazili AI cevaplari. `giden`: AI'a giden istemler."""

    def __init__(self, *cevaplar):
        self.panel = dock.KediCADPanel()
        self.panel.resize(420, 700)
        self.panel.show()
        self.ctl = self.panel.ctl
        self.cevaplar = list(cevaplar)
        self.giden, self.mesajlar = [], []
        self.ctl.mesaj.connect(lambda r, m: self.mesajlar.append(m))
        self.mesgul = False
        self.ctl.transport.mesgul_mu = lambda: self.mesgul
        self.ctl.transport.tur_gonder = self._gonder

    def _gonder(self, istem, gorsel=None):
        self.giden.append(istem)
        if self.cevaplar:
            self.mesgul = True
            QtCore.QTimer.singleShot(5, self._cevapla)

    def _cevapla(self):
        c = self.cevaplar.pop(0)
        self.mesgul = False
        self.ctl.transport.tur_bitti.emit(
            c if isinstance(c, TurSonucu) else TurSonucu(metin=c))

    def bitir(self, azami=8000):
        """Zincir durulana kadar olay dongusu."""
        gecen = sakin = 0
        while gecen < azami and sakin < 4:
            bekle(40)
            gecen += 40
            kosuyor = self.mesgul or self.ctl._auto_timer.isActive()
            sakin = 0 if kosuyor else sakin + 1

    def oto(self, acik=True):
        self.panel.btn_oto.setChecked(acik)

    def dedi(self, parca):
        return any(parca in m for m in self.mesajlar)


def belge(ad):
    d = App.newDocument(ad)
    d.UndoMode = 1
    return d


def adlar(d):
    return sorted(o.Name for o in d.Objects)


try:
    izin.ver()
    _yaz("--- kapaliyken eski davranis")
    d = belge("Kapali")
    s = Sahne(kutu("A1"), "bitti")
    s.ctl.gonder("bir kutu")
    s.bitir()
    kontrol("dugme kapali basliyor", not s.panel.btn_oto.isChecked()
            and not s.ctl.full_auto)
    kontrol("Run'a basilmadan KOSMUYOR", adlar(d) == [], adlar(d))
    kontrol("AI'a mod notu gitmiyor", "FULL-AUTO" not in s.giden[0])

    _yaz("--- bekleyen kart varken acilinca")
    s.panel._kartlar[-1].kod.setPlainText(
        'doc.addObject("Part::Box", "Elle")')
    s.oto()
    s.bitir()
    kontrol("bekleyen kart kosuyor, EKRANDAKI kodla", adlar(d) == ["Elle"],
            adlar(d))
    kontrol("sonuc AI'a donuyor", len(s.giden) == 2, len(s.giden))
    s.panel.close()

    _yaz("--- bastan sona")
    d = belge("Zincir")
    s = Sahne(kutu("B1"), kutu("B2", 'print("olcu 10")'), kutu("B3"),
              "Bitti, uc kutu hazir.")
    s.oto()
    s.ctl.gonder("uc kutu yap")
    s.bitir()
    kontrol("uc adim da kosuyor", adlar(d) == ["B1", "B2", "B3"], adlar(d))
    # B1 hicbir sey basmiyor: eskiden boyle bir adim AI'a hic donmuyordu.
    kontrol("cikti basmayan adim zinciri DURDURMUYOR", len(s.giden) == 4,
            len(s.giden))
    kontrol("her tur mod notu tasiyor",
            all("FULL-AUTO is on" in g for g in s.giden))
    kontrol("cikti AI'a gidiyor", "olcu 10" in s.giden[2])
    kontrol("kartlar sonucu gosteriyor",
            [k.btn_calistir.text() for k in s.panel._kartlar]
            == ["Run again"] * 3
            and all(k.btn_calistir.isEnabled() for k in s.panel._kartlar))
    kontrol("her adim ayri geri alinabiliyor", len(d.UndoNames) == 3,
            list(d.UndoNames))
    kontrol("kodsuz cevapta duruyor", not s.ctl._waiting)
    s.panel.close()

    _yaz("--- hatalar")
    d = belge("Hata")
    bozuk = 'raise ValueError("%s")'
    s = Sahne(kutu("C1"), blok(bozuk % "bir"), kutu("C2"),
              blok(bozuk % "iki"), kutu("C3"),
              blok(bozuk % "uc"), kutu("C4"), "bitti")
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("duzeltme hakki ADIM basina (3 ayri hata asiliyor)",
            adlar(d) == ["C1", "C2", "C3", "C4"], adlar(d))
    s.panel.close()

    d = belge("AyniHata")
    s = Sahne(*[blok(bozuk % "hep ayni", "x%d" % i) for i in range(6)])
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("ayni hata tekrarlayinca duruyor", len(s.giden) == 2,
            len(s.giden))
    s.panel.close()

    d = belge("Iptal")
    s = Sahne(kutu("D1"), TurSonucu(hata_mi=True, aciklama="cancelled"),
              kutu("D2"))
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("iptal zinciri durduruyor", adlar(d) == ["D1"]
            and len(s.giden) == 2, (adlar(d), len(s.giden)))
    s.panel.close()

    _yaz("--- bir cevapta birden cok blok")
    d = belge("Coklu")
    s = Sahne(blok('print("birinci olcum")', "olc") + kutu("E1"), "bitti")
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("ikisi de kosuyor", adlar(d) == ["E1"], adlar(d))
    kontrol("tek turda IKISININ sonucu gidiyor", len(s.giden) == 2
            and "birinci olcum" in s.giden[1] and "E1" in s.giden[1],
            len(s.giden))
    s.panel.close()

    d = belge("CokluHata")
    s = Sahne(blok(bozuk % "ilk", "ilk") + kutu("E2"), "bitti")
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("ilki patlarsa ikincisi kosmuyor", adlar(d) == [], adlar(d))
    kontrol("AI kosmadigini ogreniyor", "NOT RUN" in s.giden[1])
    s.panel.close()

    _yaz("--- geri alma")
    d = belge("GeriAl")
    s = Sahne(kutu("F1"), "Yanlis oldu.\nGERI-AL", kutu("F2"), "bitti")
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("AI geri alip devam ediyor", adlar(d) == ["F2"], adlar(d))
    s.panel.close()

    d = belge("GeriAlRed")
    s = Sahne("GERI-AL\n" + kutu("F3"), "tamam")
    s.oto()
    d.openTransaction("elle")
    d.addObject("Part::Box", "Benim")
    d.commitTransaction()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("geri alma REDDEDILDIYSE yanindaki kod kosmuyor",
            adlar(d) == ["Benim"], adlar(d))
    s.panel.close()

    _yaz("--- ayni kod")
    d = belge("Tekrar")
    ayni = kutu("G1")
    s = Sahne(ayni, ayni, "bitti")
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("ayni kod ikinci kez kosmuyor, AI'a soyleniyor",
            adlar(d) == ["G1"] and "NOT run" in s.giden[-1], adlar(d))
    s.panel.close()

    _yaz("--- durma kosullari")
    d1, d2 = belge("Asil"), belge("Baska")
    App.setActiveDocument(d1.Name)
    s = Sahne(kutu("H1"), "bitti")
    s.oto()
    s.ctl.gonder("is")
    App.setActiveDocument(d2.Name)
    s.bitir()
    kontrol("baska belgeye gecilince KOSMUYOR", adlar(d2) == []
            and s.dedi("Full-auto paused"), (adlar(d2), s.mesajlar[-2:]))
    App.setActiveDocument(d1.Name)
    s.panel._kartlar[-1].btn_calistir.click()
    s.bitir()
    kontrol("dogru belgede Run ile devam ediyor", adlar(d1) == ["H1"]
            and len(s.giden) == 2, (adlar(d1), len(s.giden)))
    s.panel.close()

    d = belge("Diyalog")
    s = Sahne(kutu("I1"), "bitti")
    acik = [True]
    s.ctl._dialog_open = lambda: acik[0]
    s.oto()
    s.ctl.gonder("is")
    bekle(1300)
    kontrol("acik diyalog/cizim varken bekliyor", adlar(d) == []
            and sum("waiting" in m for m in s.mesajlar) == 1,
            (adlar(d), s.mesajlar[-2:]))
    acik[0] = False
    bekle(1200)
    s.bitir()
    kontrol("kapaninca kendisi devam ediyor", adlar(d) == ["I1"], adlar(d))
    s.panel.close()

    d = belge("Sinir")
    asil_sinir, cv._AUTO_LIMIT = cv._AUTO_LIMIT, 3
    s = Sahne(*[blok("print(%d)" % i, "p%d" % i) for i in range(8)])
    s.oto()
    s.ctl.gonder("is")
    s.bitir()
    kontrol("ust sinirda duruyor", len(s.giden) == 4
            and s.dedi("3 runs in a row"), len(s.giden))
    s.panel._kartlar[-1].btn_calistir.click()
    s.bitir()
    # 4 istem + elle kosulan kart + yeniden 3 otomatik kosu.
    kontrol("Run'a basinca kaldigi yerden suruyor, yine sinira kadar",
            len(s.giden) == 8, len(s.giden))
    cv._AUTO_LIMIT = asil_sinir
    s.panel.close()

    d = belge("Kapatma")
    s = Sahne(kutu("J1"), kutu("J2"), "bitti")
    s.oto()
    s.ctl.gonder("is")
    s.oto(False)
    s.bitir()
    kontrol("dugme kapatilinca gelen kart BEKLIYOR", adlar(d) == []
            and len(s.panel._kartlar) == 1, adlar(d))
    s.panel.close()

    d = belge("YeniSohbet")
    s = Sahne(kutu("K1"))
    s.ctl.gonder("is")
    s.bitir()
    s.ctl.yeni_sohbet()
    s.oto()
    s.bitir()
    kontrol("yeni sohbet eski karti kosturmuyor", adlar(d) == [], adlar(d))
    s.panel.close()

    _yaz("--- panel")
    mw = QtWidgets.QMainWindow()
    dk = QtWidgets.QDockWidget(mw)
    p = dock.KediCADPanel(dk)
    dk.setWidget(p)
    mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dk)
    diger = QtWidgets.QDockWidget(mw)
    mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, diger)
    mw.resize(900, 700)
    mw.show()
    p.btn_oto.setChecked(True)
    mw.tabifyDockWidget(dk, diger)
    diger.raise_()
    app.processEvents()
    kontrol("baska sekmenin ARKASINDA kalinca acik kaliyor",
            p.btn_oto.isChecked())
    dk.raise_()
    app.processEvents()
    p.grab().save(os.path.join(KOK, "tests", "_gunlukler", "tam_oto.png"))
    dk.close()
    app.processEvents()
    kontrol("panel KAPATILINCA kapaniyor", not p.btn_oto.isChecked()
            and not p.ctl.full_auto)
    kontrol("dugme @ Selection ve atas ile ayni boyda",
            p.btn_oto.height() == p.btn_ek.height(),
            (p.btn_oto.height(), p.btn_ek.height()))
    kontrol("panel dar kalabiliyor", p.minimumSizeHint().width() <= 400,
            p.minimumSizeHint().width())
    _yaz("       panel asgari genislik: %d px" % p.minimumSizeHint().width())
    _yazilan = []
    p.mesaj_ekle = lambda r, m: _yazilan.append(m)
    p._tam_oto(True)
    p._tam_oto(False)
    kontrol("Full-auto uyarisi panelin ICINDE: denetimsiz kod, tam yetki",
            "Nobody checks that code" in _yazilan[0]
            and "full permissions" in _yazilan[0], _yazilan)
    kontrol("izin metni Full-auto'yu soyluyor",
            "Full-auto" in izin.soru_metni())
    mw.close()
except Exception:                                                # noqa: BLE001
    import traceback
    kontrol("beklenmeyen hata", False, traceback.format_exc())
finally:
    config.metin, config.yaz = _asil

_yaz("=" * 70)
_yaz("GECTI %d   BASARISIZ %d" % (gecti, basarisiz))
