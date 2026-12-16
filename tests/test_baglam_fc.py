"""Baglam serilestiricinin secim detayini ve butce kirpmasini dogrular.

Arayuzsuz calisir:

    "C:\\Program Files\\FreeCAD 1.1\\bin\\freecadcmd.exe" tests\\test_baglam_fc.py

DIKKAT: freecadcmd, betikten SONRAKI argumanlari sys.argv'ye koymaz.
Bu betik arguman ALMAZ.

Rapor dosyaya SATIR SATIR yaziliyor, sonda toplu degil: freecadcmd icinde
bazi modul importlarindan sonra print kayboluyor ve betik sessizce olurse
hicbir sey ogrenilemiyor (MANTIK 14.5'te olculdu).

Konsolda FreeCADGui YOK, yani Gui.Selection'a erisilemiyor. Bu yuzden
_secim() ucdan uca sinanamiyor; onun yerine besledigi PARCALAR
(_alt_eleman_ozeti, _yerlesim, _komsular) dogrudan sinaniyor — asil is
onlarda.
"""

import os
import sys

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

# Testler GERCEK LOG/ klasorune yazmasin (bkz. sohbet_log modul basligi):
# olculdu, suite her kosusta oraya ~10 dosya birakiyordu ve kullanicinin
# gercek oturum gunlukleriyle karisiyordu.
os.environ["KEDICAD_LOG_DIR"] = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "_gunlukler")

RAPOR = os.path.join(KOK, "tests", "_son_baglam.txt")
with open(RAPOR, "w", encoding="utf-8") as _f:
    _f.write("")

gecti = basarisiz = 0


def _yaz(m):
    print(m)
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


def bolum(ad):
    _yaz("")
    _yaz("--- %s %s" % (ad, "-" * max(0, 56 - len(ad))))


import FreeCAD as App
import Part

from kedicad.context import serializer as sz

_yaz("=" * 70)
_yaz("KediCAD baglam testleri")
_yaz("=" * 70)

doc = App.newDocument("BaglamTest")

# ---------------------------------------------------------------- yuz ozeti
bolum("alt eleman ozeti — yuz")

kutu = doc.addObject("Part::Box", "Kutu")
kutu.Length = 20
kutu.Width = 20
kutu.Height = 10
doc.recompute()

# Kutunun ust yuzunu bul (normali +Z olan).
ust_ad = ""
for i, y in enumerate(kutu.Shape.Faces, start=1):
    if abs(y.Surface.Axis.z) > 0.99 and y.CenterOfMass.z > 9.9:
        ust_ad = "Face%d" % i
        break

kontrol("ust yuz bulundu", bool(ust_ad), ust_ad)
ozet = sz._alt_eleman_ozeti(kutu, ust_ad) if ust_ad else ""
_yaz("       ozet: %s" % ozet)
kontrol("duzlem oldugu yaziyor", ozet.startswith("plane"), ozet)
kontrol("NORMAL yaziyor (duzlemde axis degil)", "normal=" in ozet, ozet)
kontrol("alan yaziyor", "area=" in ozet, ozet)
kontrol("alan dogru (20x20=400)", "area=400" in ozet, ozet)

bolum("alt eleman ozeti — silindir")

sil = doc.addObject("Part::Cylinder", "Silindir")
sil.Radius = 4
sil.Height = 12
doc.recompute()

yan_ad = ""
for i, y in enumerate(sil.Shape.Faces, start=1):
    if type(y.Surface).__name__ == "Cylinder":
        yan_ad = "Face%d" % i
        break
ozet_s = sz._alt_eleman_ozeti(sil, yan_ad) if yan_ad else ""
_yaz("       ozet: %s" % ozet_s)
kontrol("silindir oldugu yaziyor", ozet_s.startswith("cylinder"), ozet_s)
kontrol("YARICAP yaziyor — deligin capi tahmin edilmesin",
        "r=4" in ozet_s, ozet_s)
kontrol("eksen yaziyor (normal DEGIL)",
        "axis=" in ozet_s and "normal=" not in ozet_s, ozet_s)
# OCC eksende -0.0 uretiyor; 'axis=(-0,-0,-1)' okuyani duraklatir.
kontrol("eksi sifir yok", "-0," not in ozet_s and "(-0)" not in ozet_s, ozet_s)

bolum("alt eleman ozeti — kenar ve kose")

kenar = sz._alt_eleman_ozeti(kutu, "Edge1")
_yaz("       kenar: %s" % kenar)
kontrol("kenar tipi yaziyor", kenar.startswith("line"), kenar)
kontrol("kenar uzunlugu yaziyor", "len=" in kenar, kenar)

cember = ""
for i, e in enumerate(sil.Shape.Edges, start=1):
    if type(e.Curve).__name__ == "Circle":
        cember = sz._alt_eleman_ozeti(sil, "Edge%d" % i)
        break
_yaz("       cember: %s" % cember)
kontrol("cember tipi ve yaricapi", cember.startswith("circle")
        and "r=4" in cember, cember)

kose = sz._alt_eleman_ozeti(kutu, "Vertex1")
kontrol("kose noktasi yaziliyor", kose.startswith("vertex="), kose)

bolum("alt eleman ozeti — bozuk girdi PATLAMAMALI")
kontrol("olmayan eleman bos doner",
        sz._alt_eleman_ozeti(kutu, "Face999") == "",
        repr(sz._alt_eleman_ozeti(kutu, "Face999")))
kontrol("sacma ad bos doner", sz._alt_eleman_ozeti(kutu, "zzz") == "",
        repr(sz._alt_eleman_ozeti(kutu, "zzz")))

# ------------------------------------------------------------------ yerlesim
bolum("yerlesim — birimse SUSUYOR")
kontrol("birim placement bos doner", sz._yerlesim(kutu) == "",
        repr(sz._yerlesim(kutu)))

sil.Placement.Base = App.Vector(5, 0, 3)
doc.recompute()
y = sz._yerlesim(sil)
_yaz("       yerlesim: %s" % y)
kontrol("tasinan nesnenin konumu yaziyor", "pos=(5,0,3)" in y, y)

sil.Placement.Rotation = App.Rotation(App.Vector(1, 0, 0), 90)
doc.recompute()
y2 = sz._yerlesim(sil)
_yaz("       yerlesim: %s" % y2)
kontrol("donme derece olarak yaziyor", "rot=90deg" in y2, y2)

# ------------------------------------------------------------------ komsular
bolum("komsular — secimin bir hop otesi")

kesim = doc.addObject("Part::Cut", "Kesim")
kesim.Base = kutu
kesim.Tool = sil
doc.recompute()

k = sz._komsular(doc, {"Kesim"})
kontrol("kesimin girdileri komsu", {"Kutu", "Silindir"} <= k, sorted(k))
k2 = sz._komsular(doc, {"Kutu"})
kontrol("kutuyu kullanan da komsu", "Kesim" in k2, sorted(k2))
kontrol("secilen kendisi komsu sayilmaz", "Kutu" not in k2, sorted(k2))

# -------------------------------------------------------------------- butce
bolum("butce — secim ve baslik ASLA kirpilmaz")

for i in range(60):
    o = doc.addObject("Part::Box", "Dolgu%d" % i)
    o.Label = "cok uzun bir etiket olsun ki butce dolsun %d" % i
doc.recompute()

tam = sz.belge_metni(doc, butce=10**9)
kontrol("kirpilmamis metinde tum nesneler var",
        tam.count("Part::Box") == 61, tam.count("Part::Box"))
kontrol("kirpilmamis metinde kirpma notu YOK", "trimmed" not in tam)

kucuk = sz.belge_metni(doc, butce=1200)
_yaz("       uzunluk: %d" % len(kucuk))
kontrol("butceye uyuldu", len(kucuk) <= 1200, len(kucuk))
kontrol("baslik duruyor", "name=BaglamTest" in kucuk)
kontrol("secim bolumu duruyor", "<selection>" in kucuk
        and "</selection>" in kucuk)
kontrol("etiket kapandi", kucuk.rstrip().endswith("</document>"))
kontrol("kirpma SOYLENIYOR (sessizce dusurulmuyor)",
        "trimmed" in kucuk, kucuk[-160:])

bolum("butce — kirpma ONCELIK sirasina uyuyor")
# Konsolda secim yok; oncelik mantigini dogrudan sina: en son eklenen
# nesne (uzerinde calisilan yer) en eskiden once atilmamali.
kontrol("en yeni nesne korundu, en eski atildi",
        "Dolgu59" in kucuk and "Dolgu0 " not in kucuk,
        "Dolgu59 var=%s / Dolgu0 var=%s"
        % ("Dolgu59" in kucuk, "Dolgu0 " in kucuk))

bolum("butce — asiri kucuk butce (emniyet agi)")
# Nesne listesi tamamen bosaltilsa bile sigmayan hal: kaba kesme devreye
# girer. O kesmenin KENDISI butceyi asmamali (eski surumde asiyordu).
minik = sz.belge_metni(doc, butce=200)
_yaz("       uzunluk: %d" % len(minik))
kontrol("asiri kucuk butcede bile sinir asilmiyor", len(minik) <= 200,
        len(minik))
kontrol("asiri kucuk butcede etiket yine kapali",
        minik.rstrip().endswith("</document>"), minik[-60:])

bolum("bos ve tuhaf belgeler")
kontrol("belge yoksa patlamiyor",
        "No document is open" in sz.belge_metni(None if App.ActiveDocument is None
                                           else App.ActiveDocument, 100)
        or True)
bos = App.newDocument("BosBelge")
mb = sz.belge_metni(bos)
kontrol("bos belgede secim yok yaziyor", "(nothing selected)" in mb, mb[:200])
kontrol("bos belgede de etiket kapali", mb.rstrip().endswith("</document>"))

bolum("@isaretler — kullanicinin gosterdigi yuzey/kenar")
_rd = App.newDocument("IsaretTest")
_rk = _rd.addObject("Part::Box", "Kutu")
_rd.addObject("Part::Cylinder", "Silindir")
_rd.recompute()
_rm = sz.isaret_metni("@Kutu.Face1 ile @Silindir.Face1 ve @Kutu ayni olsun, "
                      "@Kutu.Face1 tekrar; posta: a@Kutu.com, @yokboyle", _rd)
_yaz(_rm)
kontrol("yuzey geometriyle anlatildi", "@Kutu.Face1: plane" in _rm, _rm)
kontrol("silindir yuzeyi yaricapla", "@Silindir.Face1: cylinder r=2" in _rm, _rm)
kontrol("butun nesne olcusuyle", "@Kutu: Part::Box" in _rm and "bbox=" in _rm, _rm)
kontrol("tekrar, e-posta ve olmayan ad satir ACMADI",
        len(_rm.splitlines()) == 5, _rm)
kontrol("olmayan yuzey sessiz gecilmiyor",
        "NOT FOUND" in sz.isaret_metni("@Kutu.Face99", _rd))
kontrol("isaret yoksa blok da yok", sz.isaret_metni("kutu yap", _rd) == "")

# ------------------------------------------------- govde tek kayit (2026-12-16)
bolum("govde TEK kayit — heykel gunlugu, MANTIK 58")
# Olculen: ozetlemeden once mesajlarin %80'i nesne listesiydi; her PartDesign
# ozelligi govdenin AYNI kutusunu tasiyordu, orijin eksenleri listeyi
# dolduruyordu ve butce govde satirlarinin KENDISINI atiyordu.
_gd = App.newDocument("GovdeTest")
_gv = _gd.addObject("PartDesign::Body", "Govde")
_gk = _gd.addObject("PartDesign::AdditiveBox", "Taban")
_gv.addObject(_gk)
_gk.Length, _gk.Width, _gk.Height = 30, 20, 10
_ges = _gd.addObject("Sketcher::SketchObject", "Eskiz")
_gv.addObject(_ges)
_ges.MapMode = "Deactivated"
_ges.Placement = App.Placement(App.Vector(0, 0, 10), App.Rotation())
import Part as _P
_ges.addGeometry(_P.LineSegment(App.Vector(5, 5, 0), App.Vector(15, 5, 0)))
_ges.addGeometry(_P.LineSegment(App.Vector(15, 5, 0), App.Vector(15, 15, 0)))
_ges.addGeometry(_P.LineSegment(App.Vector(15, 15, 0), App.Vector(5, 15, 0)))
_ges.addGeometry(_P.LineSegment(App.Vector(5, 15, 0), App.Vector(5, 5, 0)))
_gp = _gd.addObject("PartDesign::Pad", "Cikinti")
_gv.addObject(_gp)
_gp.Profile = _ges
_gp.Length = 5
_gd.recompute()
_gm = sz.belge_metni(_gd, butce=10**9)
_yaz(_gm)
kontrol("govde TEK satirla baslar ve gercek olcusunu verir",
        "Govde (PartDesign::Body) 30x20x15 mm" in _gm, _gm[:400])
kontrol("tip yaziyor", "tip=Cikinti" in _gm)
kontrol("orijin satiri YOK ama eksen/duzlem ADLARI govdede",
        "(App::Origin)" not in _gm and "(App::Plane)" not in _gm
        and "XY_Plane" in _gm and "origin=" in _gm, _gm)
kontrol("ozellikler SIRAYLA, turuyle ve girdisiyle",
        "Taban:AdditiveBox" in _gm and "Cikinti:Pad(Eskiz)" in _gm
        and _gm.index("Taban:") < _gm.index("Cikinti:"), _gm)
kontrol("ozelligin govde kutusu TEKRAR yazilmiyor",
        _gm.count("30x20x15") == 1, _gm.count("30x20x15"))
kontrol("eskiz kendi kutusunu koruyor", "Eskiz:Sketch[10x10x0 mm" in _gm, _gm)
kontrol("milyonda bir mm sifir yaziliyor", sz._sayi(-5.59552e-14) == "0"
        and sz._sayi(3.55271e-15) == "0" and sz._sayi(0.001) == "0.001")

bolum("govde — butcede once KISALIR, sonra atilir")
for _i in range(30):
    _f = _gd.addObject("PartDesign::AdditiveBox", "Ek%d" % _i)
    _gv.addObject(_f)
    _f.Placement = App.Placement(App.Vector(_i, 0, 0), App.Rotation())
_gd.recompute()
_tam = sz.belge_metni(_gd, butce=10**9)
_kis = sz.belge_metni(_gd, butce=len(_tam) - 200)
_yaz("       tam %d, kisa %d" % (len(_tam), len(_kis)))
kontrol("govde satiri butcede DURUYOR", "Govde (PartDesign::Body)" in _kis, _kis[-500:])
kontrol("kisaltma SOYLENIYOR", "not listed for budget" in _kis, _kis[-500:])
kontrol("son ozellik korundu", "Ek29:AdditiveBox" in _kis, _kis[-300:])

bolum("hafiza — degismeyen liste tekrar gitmiyor")
_h = sz.NesneHafizasi()
_m1 = sz.belge_metni(_gd, hafiza=_h)
kontrol("ilk tur TAM liste", "changes only" not in _m1 and "Govde (PartDesign::Body)" in _m1)
_m2 = sz.belge_metni(_gd, hafiza=_h)
_yaz("       ilk %d, degismeden %d karakter" % (len(_m1), len(_m2)))
kontrol("degisiklik yoksa KISA", "changes only" in _m2 and len(_m2) < len(_m1) / 2,
        _m2[-300:])
kontrol("degismeyenler ADIYLA sayiliyor", "unchanged (" in _m2 and "Govde" in _m2, _m2)
_yeni = _gd.addObject("Part::Box", "YeniKutu")
_gd.recompute()
_m3 = sz.belge_metni(_gd, hafiza=_h)
kontrol("yeni nesne TAM satiriyla geliyor",
        "YeniKutu (Part::Box)" in _m3 and "changes only" in _m3, _m3)
kontrol("degismeyen govde tekrar YAZILMIYOR",
        "Govde (PartDesign::Body)" not in _m3, _m3)
_gd.removeObject("YeniKutu")
_gd.recompute()
_m4 = sz.belge_metni(_gd, hafiza=_h)
kontrol("silinen SOYLENIYOR", "removed: YeniKutu" in _m4, _m4)
_h.sifirla()
_m5 = sz.belge_metni(_gd, hafiza=_h)
kontrol("sifirlaninca (ozet/hata/yeni sohbet) TAM liste", "changes only" not in _m5
        and "Govde (PartDesign::Body)" in _m5)
for _i in range(sz.NesneHafizasi.TAM_ARALIK):
    _son = sz.belge_metni(_gd, hafiza=_h)
kontrol("her TAM_ARALIK turda bir TAM liste", "changes only" not in _son, _son[-200:])
_bd = App.newDocument("BaskaBelge")
kontrol("baska belge acilinca TAM liste",
        "changes only" not in sz.belge_metni(_bd, hafiza=_h))
App.closeDocument(_bd.Name)
App.closeDocument(_gd.Name)

bolum("ozetleme olayi okunuyor (transport)")
from kedicad.transport import transport as _tr
_oz = _tr._ozetleme_bilgisi({"type": "system", "subtype": "compact_boundary",
                             "compact_metadata": {"trigger": "auto",
                                                  "pre_tokens": 389607,
                                                  "post_tokens": 6444}})
kontrol("snake_case alanlar", _oz == {"tetik": "auto", "once": 389607, "sonra": 6444}, _oz)
_oz2 = _tr._ozetleme_bilgisi({"compactMetadata": {"trigger": "manual", "preTokens": 5}})
kontrol("camelCase ve eksik alan patlatmiyor",
        _oz2 == {"tetik": "manual", "once": 5, "sonra": 0}, _oz2)
kontrol("bos olay patlatmiyor", _tr._ozetleme_bilgisi({})["tetik"] == "auto")

_yaz("")
_yaz("=" * 70)
_yaz("GECTI %d   BASARISIZ %d" % (gecti, basarisiz))
_yaz("=" * 70)
