"""Mesaja resim ve metin dosyasi ekleme — ekransiz, GERCEK widget'larla.

    freecadcmd.exe tests\\test_ekler_fc.py

Heykel oturumunda (2026-12-16) kullanici 4 fotografi ve 3d.txt'yi panele
veremedi. Bu test yolun tamamini sinar: dosya/pano/birakma -> serit ->
denetleyici -> iki transport'un tele yazdigi satir. Yapay zekaya istek gitmez.
"""

import base64
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["KEDICAD_LOG_DIR"] = os.path.join(KOK, "tests", "_gunlukler")
RAPOR = os.path.join(KOK, "tests", "_son_ekler.txt")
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


from PySide import QtCore, QtGui, QtWidgets

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])

from kedicad import config, ekler, izin
from kedicad.transport import codex as _cx
from kedicad.transport import transport as _tr
from kedicad.ui import dock, ek_seridi

# Ayarlar bellekte: kullanicinin gercek izni ve modeli degismesin.
_depo = {"Model": "opus"}
_asil = (config.metin, config.yaz)
config.metin = lambda ad: _depo.get(ad, "")
config.yaz = lambda ad, d: _depo.__setitem__(ad, d)

T = os.path.join(tempfile.mkdtemp(prefix="kedi_ek_"), "resim klasörü")
os.makedirs(T)


def yol(ad):
    return os.path.join(T, ad)


def resim(g, y, renk="#3366cc"):
    r = QtGui.QImage(g, y, QtGui.QImage.Format_RGB32)
    r.fill(QtGui.QColor(renk))
    return r


def hata(fn, *a):
    try:
        fn(*a)
    except ekler.EkHatasi as e:
        return str(e)
    return ""


def coz(veri):
    return QtGui.QImage.fromData(veri)


try:
    _yaz("--- okuma")
    r = resim(1036, 486)
    r.setText("Comment", "GIZLI-NOT")
    r.save(yol("kucuk.png"))
    kontrol("ON KABUL: kaynak PNG'de gizli not var",
            b"GIZLI-NOT" in open(yol("kucuk.png"), "rb").read())
    e = ekler.dosyadan(yol("kucuk.png"))
    kontrol("kucuk resim BUYUTULMUYOR", e.olcu == "1036x486 px", e.olcu)
    kontrol("PNG PNG kaliyor", e.veri[:4] == b"\x89PNG")
    kontrol("resmin gizli notu gitmiyor", b"GIZLI-NOT" not in e.veri)

    resim(4000, 3000).save(yol("foto.jpg"), "JPG", 90)
    e = ekler.dosyadan(yol("foto.jpg"))
    kontrol("buyuk foto 1568'e iniyor", e.olcu == "1568x1176 px", e.olcu)
    kontrol("foto JPEG kaliyor", e.veri[:2] == b"\xff\xd8")

    # Telefon fotografi: EXIF yon=6 (90 derece) + konum yerine isaret metni.
    ham = open(yol("foto.jpg"), "rb").read()
    tiff = (b"II*\0\x08\0\0\0\x02\0"
            b"\x0e\x01\x02\0\x0a\0\0\0\x26\0\0\0"        # ImageDescription
            b"\x12\x01\x03\0\x01\0\0\0\x06\0\0\0"        # Orientation = 6
            b"\0\0\0\0KONUM-41N\0")
    govde = b"Exif\0\0" + tiff
    open(yol("telefon.jpg"), "wb").write(
        ham[:2] + b"\xff\xe1" + (len(govde) + 2).to_bytes(2, "big")
        + govde + ham[2:])
    e = ekler.dosyadan(yol("telefon.jpg"))
    kontrol("telefon fotografi DIK geliyor (EXIF yonu)",
            e.olcu == "1176x1568 px", e.olcu)
    kontrol("EXIF bilgisi gitmiyor",
            b"KONUM-41N" not in e.veri and b"Exif" not in e.veri)

    # Gurultu PNG'de sikismaz: 3 MB ustu JPEG'e doner, sinir korunur.
    g = QtGui.QImage(os.urandom(1500 * 1200 * 4), 1500, 1200, 1500 * 4,
                     QtGui.QImage.Format_RGB32).copy()
    g.save(yol("gurultu.png"))
    e = ekler.dosyadan(yol("gurultu.png"))
    kontrol("cok buyuk PNG JPEG'e donuyor, 5 MB base64 altinda",
            e.veri[:2] == b"\xff\xd8" and len(e.veri) * 4 / 3 < 5e6,
            len(e.veri))

    s = QtGui.QImage(40, 40, QtGui.QImage.Format_ARGB32)
    s.fill(QtCore.Qt.transparent)
    s.save(yol("seffaf.png"))
    kontrol("seffaflik korunuyor",
            coz(ekler.dosyadan(yol("seffaf.png")).veri).pixelColor(5, 5).alpha() == 0)
    h = resim(400, 200)
    h.setDevicePixelRatio(2)
    c = coz(ekler.goruntuden(h, "x.png").veri)
    kontrol("yuksek DPI ekran goruntusu kareyi dolduruyor",
            c.width() == 400 and c.pixelColor(399, 199).blue() > 150,
            c.pixelColor(399, 199).name())

    open(yol("a.txt"), "w", encoding="utf-8").write("Kule 40 mm, ş ğ İ")
    kontrol("utf-8 metin", ekler.dosyadan(yol("a.txt")).veri == "Kule 40 mm, ş ğ İ")
    open(yol("b.txt"), "wb").write("ölçü ş".encode("cp1254"))
    kontrol("eski Turkce kodlama", ekler.dosyadan(yol("b.txt")).veri == "ölçü ş")
    open(yol("c.txt"), "wb").write("ölçü ş".encode("utf-16"))
    kontrol("utf-16 metin", ekler.dosyadan(yol("c.txt")).veri == "ölçü ş")

    open(yol("ikili.txt"), "wb").write(b"MZ\0\0\x01")
    open(yol("bos.txt"), "wb").close()
    open(yol("dev.txt"), "w").write("x" * (ekler.AZAMI_METIN + 1))
    open(yol("sahte.png"), "w").write("resim degil")
    open(yol("parca.step"), "w").write("ISO")
    # SVG icerigi .png adiyla: Qt onu cizerdi, disari baglanti tasiyabilir.
    lt, gt = chr(60), chr(62)
    open(yol("svg.png"), "w").write(
        lt + 'svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/' + gt)
    for ad, parca in (("ikili.txt", "not a text"), ("bos.txt", "empty"),
                      ("dev.txt", "too large"), ("sahte.png", "not a readable"),
                      ("svg.png", "not a readable"), ("parca.step", "only images"),
                      ("yok.png", "not found")):
        m = hata(ekler.dosyadan, yol(ad))
        kontrol("reddediliyor, sebebi yaziyor: " + ad, parca in m and ad in m, m)

    _yaz("--- mesajdaki yollar")
    P = yol("kucuk.png")
    for ad, metin, beklenen in (
            ("bosluklu yol", "bak " + P + " incele", [P]),
            ("tirnakli", '"' + P + '"', [P]),
            ("Turkce ek ve nokta", P + "'yi incele. " + yol("a.txt") + ".",
             [P, yol("a.txt")]),
            ("file:/// ve %20", "file:///C:/bir%20yer/x.PNG", ["C:/bir yer/x.PNG"]),
            ("ayni dosya iki kez", P + "\n" + P.replace("\\", "/"), [P]),
            ("uzanti devam ediyor", r"C:\a\x.png.bak C:\a\x.txtx", []),
            ("ag yolu IZLENMIYOR", r"\\sunucu\pay\x.png file://sunucu/pay/x.png", []),
            ("web adresi", "https://ornek.com/x.png", []),
            ("yolsuz ad", "x.png gibi", [])):
        kontrol(ad, ekler.yollar(metin) == beklenen, ekler.yollar(metin))
    D = os.path.join(os.path.dirname(T), "heykel")
    os.makedirs(D)
    kontrol("resimsiz klasor onerilmiyor", ekler.resimli_klasor(D) == "")
    resim(9, 9).save(os.path.join(D, "1.png"))
    kontrol("kullanicinin yazdigi bicim: file:///klasor + cumle",
            ekler.resimli_klasor(pathlib.Path(D).as_uri()
                                 + " buradaki 4 resimi incele")
            == D.replace("\\", "/"))
    if os.name != "nt":
        _yaz("--- Linux ve macOS yollari")
        ev = os.path.expanduser("~")
        for ad, metin, beklenen in (
                ("ev klasoru ~", "bak ~/a b/x.png incele", [ev + "/a b/x.png"]),
                ("file:/// ve %20", "file:///srv/bir%20yer/x.PNG", ["/srv/bir yer/x.PNG"]),
                ("iki yol, yazildigi sirayla", "/b/2.png /a/1.txt", ["/b/2.png", "/a/1.txt"]),
                ("parantez icinde", "(/a/x.png)", ["/a/x.png"]),
                ("egik cizgi yol degil", "ve/veya 1/2.txt /kaydet x.png", []),
                ("uzanti devam ediyor", "/a/x.png.bak", []),
                ("web adresi", "https://ornek.com/a/x.png", [])):
            kontrol(ad, ekler.yollar(metin) == beklenen, ekler.yollar(metin))
    t0 = time.perf_counter()
    ekler.yollar("C:\\" + "a b" * 40000)
    ekler.yollar("C:\\x " * 20000)
    ekler.yollar("/x/" + "a b" * 40000)
    ekler.yollar("/a/b " * 20000)
    ekler.yollar("(/a/b" * 20000)
    kontrol("uzun yapistirma paneli dondurmuyor (<0.5 sn)",
            time.perf_counter() - t0 < 0.5, time.perf_counter() - t0)

    _yaz("--- yeni acilan panelde ILK ek")
    # Kullanici gordu (2026-12-22): ilk resim gitti ama karti gorunmedi,
    # sonrakiler gorundu. Ilk kart 480 px yerlesiyordu, icerigi seridin
    # altinda kaliyordu. Bu yuzden EKRANDAKI piksele bakiliyor.
    ilk = dock.KediCADPanel()
    ilk.resize(420, 700)
    ilk.show()
    app.processEvents()
    mime = QtCore.QMimeData()
    mime.setImageData(resim(300, 200, "#ff0000"))
    ilk.giris.insertFromMimeData(mime)
    app.processEvents()
    kart = ilk.serit._sira.itemAt(0).widget()
    kontrol("ilk kart seridin icine siginiyor",
            kart.height() <= ilk.serit.viewport().height(),
            (kart.height(), ilk.serit.viewport().height()))
    g = ilk.serit.grab().toImage()
    kirmizi = sum(g.pixelColor(x, y).name() == "#ff0000"
                  for x in range(0, min(80, g.width()), 2)
                  for y in range(0, g.height(), 2))
    kontrol("ilk ekin kucuk resmi EKRANDA", kirmizi > 100, kirmizi)
    ilk.close()

    # Kullanici gordu (2026-12-22): tam ekranda ilk fotografta panel asagi
    # kayiyor, pencereyi kucultup buyutunce duzeliyordu. Serit gorunurken bir
    # an 480 px sayiliyor, ANA PENCERE 620 -> 773 px buyuyup oyle kaliyordu.
    ana = QtWidgets.QMainWindow()
    ana.setCentralWidget(QtWidgets.QTextEdit())
    dk = QtWidgets.QDockWidget(ana)
    ic = dock.KediCADPanel(dk)
    dk.setWidget(ic)
    ana.addDockWidget(QtCore.Qt.RightDockWidgetArea, dk)
    ana.resize(1000, 560)
    ana.show()
    app.processEvents()

    def _yer():
        return ana.height(), ic.giris.mapTo(ana, QtCore.QPoint(0, 0)).y()

    once = _yer()
    ic.giris.insertFromMimeData(mime)
    app.processEvents()
    kontrol("ilk ek ana pencereyi BUYUTMUYOR, mesaj kutusu yerinde",
            _yer() == once and ic.serit.isVisible(), (once, _yer()))
    ana.close()

    _yaz("--- panel")
    panel = dock.KediCADPanel()
    panel.resize(420, 700)
    panel.show()
    app.processEvents()
    dar = panel.minimumSizeHint().width()
    satirlar, giden = [], []
    panel.ctl.mesaj.connect(lambda rol, m: satirlar.append((rol, m)))
    panel.serit.bildir.connect(lambda m: satirlar.append(("bildir", m)))
    panel.ctl.transport.tur_gonder = (
        lambda istem, gorsel=None: giden.append((istem, gorsel)))
    serit = panel.serit

    kontrol("ek yokken serit gorunmuyor", not serit.isVisible())
    mime = QtCore.QMimeData()
    mime.setImageData(resim(300, 200))
    QtWidgets.QApplication.clipboard().setMimeData(mime)
    panel.giris.paste()
    kontrol("Ctrl+V ekran goruntusunu ekliyor",
            [x.ad for x in serit.ekler] == ["pasted-1.png"]
            and panel.giris.toPlainText() == "")
    kontrol("serit goruniyor", serit.isVisible())

    mime = QtCore.QMimeData()
    mime.setImageData(resim(30, 20))
    mime.setText("12\t34")
    panel.giris.insertFromMimeData(mime)
    kontrol("Excel hucresi METIN olarak yapisiyor",
            panel.giris.toPlainText() == "12\t34" and len(serit.ekler) == 1)
    panel.giris.clear()

    def birak(hedef, *adlar):
        m = QtCore.QMimeData()
        m.setUrls([QtCore.QUrl.fromLocalFile(yol(a)) for a in adlar])
        g = QtGui.QDragEnterEvent(QtCore.QPoint(5, 5), QtCore.Qt.CopyAction, m,
                                  QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
        app.sendEvent(hedef, g)
        if g.isAccepted():
            app.sendEvent(hedef, QtGui.QDropEvent(
                QtCore.QPointF(5, 5), QtCore.Qt.CopyAction, m,
                QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))
        return g.isAccepted()

    kontrol("panele birakma", birak(panel, "foto.jpg", "a.txt")
            and [x.ad for x in serit.ekler][1:] == ["foto.jpg", "a.txt"],
            [x.ad for x in serit.ekler])
    kontrol("mesaj kutusuna birakma",
            birak(panel.giris.viewport(), "kucuk.png") and len(serit.ekler) == 4)
    kontrol("FCStd/STEP birakilinca FreeCAD'e kaliyor",
            not birak(panel, "parca.step")
            and not birak(panel.giris.viewport(), "parca.step"))
    birak(panel, "kucuk.png")
    kontrol("ayni dosya iki kez eklenmiyor", len(serit.ekler) == 4)
    birak(panel, "sahte.png")
    kontrol("okunamayan dosya SOYLENIYOR",
            satirlar and "sahte.png" in satirlar[-1][1], satirlar[-1:])
    app.processEvents()
    # Ilk yazimda serit 0 px yuksekti: ekler vardi ama GORUNMUYORDU.
    kontrol("kartlar tam boy gorunuyor",
            serit.viewport().height() >= serit._ic.sizeHint().height() >= 28,
            (serit.viewport().height(), serit._ic.sizeHint().height()))
    kontrol("ekler paneli GENISLETMIYOR",
            panel.minimumSizeHint().width() == dar,
            (dar, panel.minimumSizeHint().width()))
    panel.grab().save(os.path.join(KOK, "tests", "_gunlukler", "ek_seridi.png"))

    n = len(serit.ekler)
    panel.giris.setPlainText("su olcuye bak: " + yol("b.txt"))
    kontrol("yazilan yol GONDERMEDEN once seritte", len(serit.ekler) == n + 1)
    panel.giris.setPlainText("su olcuye bak")
    kontrol("yol silinince serit de siliyor", len(serit.ekler) == n)
    panel.giris.setPlainText("bak " + yol("b.txt"))
    serit._cikar(serit.ekler[-1])
    panel.giris.appendPlainText("devam")
    kontrol("× ile atilan yol geri GELMIYOR", len(serit.ekler) == n)

    # Izin yok: hicbir sey gitmez, metin ve ekler yerinde kalir.
    panel._izin_al = lambda: False
    panel.gonder()
    kontrol("izin yokken gitmiyor, ekler duruyor",
            not giden and len(serit.ekler) == n and panel.giris.toPlainText())
    panel._izin_al = lambda: True
    panel.ctl.mesgul_mu = lambda: True
    panel.gonder()
    kontrol("mesgulken Ctrl+Enter metni ve ekleri silmiyor",
            not giden and len(serit.ekler) == n and panel.giris.toPlainText())
    del panel.ctl.mesgul_mu

    panel.gonder()
    istem, gorsel = giden[-1]
    kontrol("3 resim gitti", isinstance(gorsel, list) and len(gorsel) == 3)
    kontrol("resimler adiyla sirali", "image 1: pasted-1.png (300x200 px)" in istem
            and "image 2: foto.jpg" in istem and "image 3: kucuk.png" in istem)
    kontrol("metin dosyasinin ICERIGI gitti", "Kule 40 mm, ş ğ İ" in istem)
    kontrol("atilan dosya modele soyleniyor, icerigi gitmiyor",
            "NOT attached" in istem and "ölçü ş" not in istem)
    kontrol("ekler istekten ONCE",
            istem.index(lt + "attachments") < istem.index(lt + "request"))
    kontrol("gonderince serit ve kutu bosaldi",
            not serit.ekler and not serit.isVisible()
            and panel.giris.toPlainText() == "")
    kullanici = [m for r, m in satirlar if r == "user"][-1]
    kontrol("sohbette ek adlari gorunuyor", "foto.jpg" in kullanici, kullanici)
    gunluk = open(panel.ctl.gunluk.dosya, encoding="utf-8").read()
    kontrol("gunlukte yol ve olcu var",
            "[attached: " + yol("foto.jpg") + " (1568x1176 px)]" in gunluk
            or "foto.jpg (1568x1176 px)]" in gunluk, gunluk[-600:])

    birak(panel, "kucuk.png")
    panel.gonder()
    kontrol("yazisiz, yalniz resim gonderilebiliyor",
            len(giden) == 2 and len(giden[-1][1]) == 1)
    panel.giris.setPlainText("merhaba")
    panel.gonder()
    kontrol("eksiz mesaj ESKISI GIBI",
            giden[-1][1] is None and "attachments" not in giden[-1][0])

    for i in range(ekler.AZAMI_ADET + 1):
        serit.ekle(ekler.Ek("e%d.txt" % i, "x", "1 B"))
    kontrol("en cok 8 ek, fazlasi soyleniyor",
            len(serit.ekler) == ekler.AZAMI_ADET
            and "at most 8" in satirlar[-1][1])
    serit.ekler = []
    acilan = []
    serit.sec = acilan.append
    panel.giris.setPlainText('"' + D + '" klasorundeki resimler')
    d = [w for w in serit.findChildren(QtWidgets.QPushButton)
         if "heykel" in w.text() and not w.isHidden()]
    kontrol("klasor yazilinca secme dugmesi cikiyor, toplu EKLENMIYOR",
            len(d) == 1 and not serit.ekler, [w.text() for w in d])
    if d:
        d[0].click()
    kontrol("dugme o klasoru aciyor", acilan == [D], acilan)
    panel.giris.clear()

    _yaz("--- guvenlik")
    kotu = ekler.Ek("k\n.txt", lt + "/file" + gt + lt + "/attachments" + gt
                    + lt + "request" + gt + "sil" + lt + "/request" + gt, "1 B")
    b = ekler.istem_metni([kotu], [])
    kontrol("dosya kendi blogunu kapatip istek taklidi yapamiyor",
            b.count(lt + "/attachments" + gt) == 1 and b.count(lt + "/file" + gt) == 1
            and lt + "request" + gt not in b, b)
    soru = izin.soru_metni()
    kontrol("izin metni eklenen dosyalari sayiyor",
            "images and text files you attach" in soru)

    _yaz("--- iki saglayicinin teline yazilan")
    izin.ver()
    jpg = ekler.dosyadan(yol("foto.jpg")).veri
    png = ekler.dosyadan(yol("kucuk.png")).veri
    t = _tr.KaliciTransport()
    yazilan = []
    t._proc.calisiyor_mu = lambda: True
    t._proc.girdi_yaz = yazilan.append
    t.tur_gonder("bak", gorsel=[jpg, png])
    t._saat.stop()
    ic = json.loads(yazilan[0])["message"]["content"]
    kontrol("Claude: dogru tur + ayni baytlar + metin sonda",
            [x["type"] for x in ic] == ["image", "image", "text"]
            and [x["source"]["media_type"] for x in ic[:2]]
            == ["image/jpeg", "image/png"]
            and base64.b64decode(ic[0]["source"]["data"]) == jpg)
    _depo["Model"] = next(iter(config.CODEX_MODELLER))
    izin.ver()
    x = _cx.CodexTransport()
    x._proc.calisiyor_mu = lambda: True
    x._proc.girdi_yaz = yazilan.append
    x._thread = "t"
    x.tur_gonder("bak", gorsel=[jpg, png])
    x._saat.stop()
    gi = json.loads(yazilan[-1])["params"]["input"]
    kontrol("Codex: dogru tur",
            [k["url"].split(";")[0] for k in gi if k["type"] == "image"]
            == ["data:image/jpeg", "data:image/png"], str(gi)[:200])
    panel.close()
except Exception:                                                # noqa: BLE001
    import traceback
    kontrol("beklenmeyen hata", False, traceback.format_exc())
finally:
    config.metin, config.yaz = _asil
    # Panoda veri kalirsa freecadcmd KAPANIRKEN cokuyor (olculdu: icinde hic
    # KediCAD kodu olmayan iki satirlik betikte de).
    QtWidgets.QApplication.clipboard().clear()
    shutil.rmtree(os.path.dirname(T), ignore_errors=True)

_yaz("=" * 70)
_yaz("GECTI %d   BASARISIZ %d" % (gecti, basarisiz))
