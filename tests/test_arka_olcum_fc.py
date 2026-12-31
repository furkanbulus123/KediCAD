"""Arka planda olcum: suren yetmeyen ciftler ayri bir FreeCAD'de olculuyor.

AI cagrisi yok; ayri FreeCAD islemi GERCEKTEN aciliyor.
"""

import os
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["KEDICAD_LOG_DIR"] = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "_gunlukler")
RAPOR = os.path.join(KOK, "tests", "_son_arka_olcum.txt")
open(RAPOR, "w", encoding="utf-8").close()
gecti = basarisiz = 0


def _yaz(m):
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


try:
    from PySide import QtCore
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    import FreeCAD as App
    import Part
    from kedicad import arka_olcum, config
    from kedicad.conversation import ConversationController
    from kedicad.execution import dogrulama, olcum

    def bekle(kosul, azami=40):
        t = time.time()
        while not kosul() and time.time() - t < azami:
            app.processEvents(QtCore.QEventLoop.AllEvents, 20)
        return time.time() - t

    # Otomatik tarama ayni ciftleri kendisi olcup listeyi bosaltmasin.
    _tarama = dogrulama._cakisma_taramasi
    dogrulama._cakisma_taramasi = lambda *a, **k: None
    d = App.newDocument("Arka")
    d.UndoMode = 1
    for ad, x in (("A", 0), ("B", 5), ("C", 12), ("D", 100)):
        o = d.addObject("Part::Box", ad)
        o.Placement.Base.x = x
    # Tasinmis bir Part'in icinde: dunya konumu gitmeli.
    p = d.addObject("App::Part", "Kap")
    p.Placement.Base.x = 100
    e = d.addObject("Part::Box", "E")
    e.Placement.Base.x = 4
    p.addObject(e)
    d.recompute()

    class Blok:
        baslik = "olc"
        kod = ("check_overlap(doc.A, doc.B, doc.C, doc.D, doc.E, "
               "time_budget=-1)\n")

    ctl = ConversationController()
    giden, mesajlar, durumlar, asamalar = [], [], [], []
    ctl.transport.tur_gonder = lambda m, gorsel=None: giden.append(m)
    ctl.mesaj.connect(lambda r, m: mesajlar.append(m))
    ctl.durum.connect(durumlar.append)
    ctl.asama.connect(asamalar.append)
    tik = []
    saat = QtCore.QTimer()
    saat.timeout.connect(lambda: tik.append(1))
    saat.start(20)

    kontrol("bu FreeCAD'in freecadcmd'si bulundu",
            os.path.isfile(arka_olcum.freecadcmd()), arka_olcum.freecadcmd())
    klasor = config.gecici_dizini()
    onceki = set(os.listdir(klasor))
    ctl.blogu_calistir(Blok())
    kontrol("sonuc bekletiliyor, panel mesgul", ctl.mesgul_mu()
            and not giden and durumlar == ["calisiyor"], (giden, durumlar))
    kontrol("durum satiri ne yaptigini soyluyor",
            asamalar == ["measuring 3 more pairs in the background"], asamalar)
    tik.clear()
    sn = bekle(lambda: giden)
    kontrol("olcum bitti, AI'a TEK mesaj gitti (%.1f sn)" % sn,
            len(giden) == 1 and not ctl.mesgul_mu(), len(giden))
    kontrol("beklerken pencere yasiyor", len(tik) > sn * 15, (len(tik), sn))
    m = giden[0] if giden else ""
    kontrol("A-B 500 mm3, D-E 600 mm3 (tasinmis Part), B-C 300 mm3",
            "common volume 500 mm3" in m and "common volume 600 mm3" in m
            and "common volume 300 mm3" in m, m[-900:])
    kontrol("kac ciftin olculdugu yaziyor",
            "3 of the 3 pairs" in m and "NOT RUN: 3 pairs" in m, m[-900:])
    kontrol("panelde de gorunuyor",
            any("in the background" in x for x in mesajlar), mesajlar)
    kontrol("durum bosta'ya dondu", durumlar[-1] == "bosta", durumlar)
    kontrol("gecici klasor silindi", set(os.listdir(klasor)) == onceki,
            set(os.listdir(klasor)) - onceki)

    giden.clear(), mesajlar.clear()
    Blok.kod += "# iptal\n"
    ctl.blogu_calistir(Blok())
    islemler = list(ctl._arka._islemler)
    ctl.iptal()
    kontrol("Iptal: islem kapandi, mesaj gitmedi", not ctl.mesgul_mu()
            and not giden and islemler and not ctl._arka._islemler
            and any("cancelled" in x for x in mesajlar), mesajlar)
    ctl.gonder("devam")
    kontrol("...sonuc sonraki mesajla gidiyor",
            len(giden) == 1 and "NOT RUN: 3 pairs" in giden[0], giden)

    giden.clear()
    asil = arka_olcum.freecadcmd
    arka_olcum.freecadcmd = lambda: ""
    Blok.kod += "# yok\n"
    ctl.blogu_calistir(Blok())
    kontrol("freecadcmd yoksa hemen gidiyor, NOT RUN duruyor",
            len(giden) == 1 and "NOT RUN: 3 pairs" in giden[0]
            and not ctl.mesgul_mu(), giden)
    giden.clear()
    arka_olcum.freecadcmd = lambda: os.path.join(KOK, "yok.exe")
    Blok.kod += "# bozuk\n"
    ctl.blogu_calistir(Blok())
    bekle(lambda: giden, 10)
    kontrol("baslatilamazsa kilitlenmiyor", len(giden) == 1
            and "NOT RUN: 3 pair(s)" in giden[0] and not ctl.mesgul_mu(),
            giden)
    arka_olcum.freecadcmd = asil

    giden.clear()
    Blok.kod += "# yeni sohbet\n"
    ctl.blogu_calistir(Blok())
    ctl.yeni_sohbet()
    bekle(lambda: giden, 2)
    kontrol("yeni sohbet eski olcumu birakiyor",
            not giden and not ctl.mesgul_mu(), giden)
    App.closeDocument(d.Name)

    # Vida x somun: TEK cift, ama 1.1'de 4-8 sn, 26.3'te 30-40 sn. Sure siniri
    # ciftlerin arasinda bakiliyor; bu cift penceredeyken hic baslamamali.
    dogrulama._cakisma_taramasi = _tarama
    d = App.newDocument("Dis")
    d.UndoMode = 1
    giden.clear()
    Blok.kod = """
v = vida_disi(4, 1.25, 12)
k = vida_disi(4, 1.25, 12, True)
doc.recompute()
s = doc.addObject("Part::Feature", "Somun")
s.Shape = Part.makeBox(16, 16, 10, App.Vector(-8, -8, 1)).cut(k.Shape)
doc.removeObject(k.Name)
doc.recompute()
"""
    asil_olc, sayac = olcum._cift_olc, []
    olcum._cift_olc = lambda *a, **k: (sayac.append(1),
                                                 asil_olc(*a, **k))[1]
    ctl.blogu_calistir(Blok())
    kontrol("vida x somun pencerede olculmuyor, arkaya gidiyor",
            not sayac and ctl.mesgul_mu() and not giden, (sayac, giden))
    sn = bekle(lambda: giden, 88)
    kontrol("...sonucu arkadan geliyor: ic ice degil", len(giden) == 1
            and "1 of the 1 pairs" in giden[0]
            and "none of them intersect" in giden[0], (sn, giden))
    _yaz("  (vida x somun arkada %.0f sn)" % sn)
    giden.clear()
    arka_olcum.freecadcmd = lambda: ""
    olcum._cift_olc = lambda a, b, **k: (sayac.append(1), {
        "a": a.Name, "b": b.Name, "gecis": False, "hacim": 0.0})[1]
    r = olcum.cakisma_kontrol(yaz=False)
    kontrol("freecadcmd yoksa eskisi gibi pencerede olculuyor",
            sayac and r["bakilmayan"] == 0, r)
    arka_olcum.freecadcmd = asil
    olcum._cift_olc = asil_olc
    App.closeDocument(d.Name)
except Exception:
    import traceback
    kontrol("beklenmeyen hata", False, traceback.format_exc())

_yaz("GECTI %d   BASARISIZ %d" % (gecti, basarisiz))
sys.exit(1 if basarisiz else 0)
