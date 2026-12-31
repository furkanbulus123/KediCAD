"""Deterministik geometri dogrulamasini FreeCAD motorunda sinar.

Arayuzsuz calisir:

    "C:\\Program Files\\FreeCAD 1.1\\bin\\freecadcmd.exe" tests\\test_dogrulama_fc.py

DIKKAT: freecadcmd, betikten SONRAKI argumanlari sys.argv'ye koymaz.
Bu betik arguman ALMAZ.

Sinadigi asil sey su iki iddia — ikisi de burada OLCULDU, tahmin degil:

  * ters kati (negatif hacim) isValid() kontrolunu GECIYOR
  * acik kabuk da isValid() kontrolunu GECIYOR

Yani "isValid() calistirdim, temiz" demek yanlis bir guven. Dogrulama bu
ikisini ayrica ariyor; testin isi o aramanin gercekten calistigini
gostermek.

Rapor dosyaya SATIR SATIR yaziliyor (MANTIK 14.5).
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

RAPOR = os.path.join(KOK, "tests", "_son_dogrulama.txt")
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

from kedicad.execution import dogrulama as dg
from kedicad.execution.executor import CodeExecutor

_yaz("=" * 70)
_yaz("KediCAD dogrulama testleri")
_yaz("=" * 70)

doc = App.newDocument("DogrulamaTest")
doc.UndoMode = 1


def _koy(ad, sekil):
    """Ham sekli belgeye koyar. Test icin gerekli — normalde YASAK (olu sekil)."""
    o = doc.addObject("Part::Feature", ad)
    o.Shape = sekil
    doc.recompute()
    return o


# --------------------------------------------------------------- saglam kati
bolum("saglam kati — bulgu OLMAMALI")
iyi = _koy("Iyi", Part.makeBox(20, 20, 10))
r = dg.dogrula(doc, ["Iyi"])
_yaz("       " + r.metin().replace("\n", "\n       "))
kontrol("bulgu yok", r.temiz, [str(b) for b in r.bulgular])
kontrol("bakilan 1", r.bakilan == 1, r.bakilan)
kontrol("olcum yazildi", any("volume=4000" in o for o in r.olcumler), r.olcumler)
kontrol("kosan kontroller listelendi", len(r.kosan) >= 4, r.kosan)
kontrol("kosMAYAN kontrol de yazildi (sessizce temiz sayilmiyor)",
        any("self-intersection" in a for a in r.atlanan), r.atlanan)

# ------------------------------------------------------------- gercek dis olcu
bolum("DIS OLCU — egri yuzeyde Shape.BoundBox yaniliyor")
from kedicad.context import serializer as _sr
_hs = Part.makeTorus(20, 5)
kontrol("On kabul: BoundBox simidi 50'den buyuk okuyor",
        _hs.BoundBox.XLength > 51, _hs.BoundBox.XLength)
_ho = _koy("Simit", _hs)
_hr = dg.dogrula(doc, ["Simit"])
kontrol("dogrulama gercek olcuyu yaziyor: 50x50x10",
        any("bbox=50x50x10" in o for o in _hr.olcumler), _hr.olcumler)
kontrol("yapay zekaya giden baglam da", _sr._kutu(_ho).startswith("50x50x10"),
        _sr._kutu(_ho))
_ho.Shape.tessellate(0.5)
kontrol("ekrana cizildikten sonra da ayni",
        _sr._kutu(_ho).startswith("50x50x10"), _sr._kutu(_ho))
_ho.Placement.Base = App.Vector(100, 0, 0)
kontrol("tasininca yeni yeri veriyor", "@(75," in _sr._kutu(_ho),
        _sr._kutu(_ho))

# ------------------------------------------------------------------ ters kati
bolum("TERS KATI — isValid() bunu yakalamiyor")
ters_sekil = Part.makeBox(10, 10, 10).reversed()
kontrol("On kabul: isValid() ters katiya True diyor",
        ters_sekil.isValid() is True, ters_sekil.isValid())
kontrol("On kabul: hacim negatif", ters_sekil.Volume < 0, ters_sekil.Volume)

_koy("Ters", ters_sekil)
r2 = dg.dogrula(doc, ["Ters"])
_yaz("       " + r2.metin().replace("\n", "\n       "))
kontrol("ters kati YAKALANDI", any(b.tur == "reversed solid" for b in r2.bulgular),
        [str(b) for b in r2.bulgular])
kontrol("bulgu isValid'e degil hacme dayaniyor",
        any("negative" in b.ayrinti for b in r2.bulgular),
        [b.ayrinti for b in r2.bulgular])

# ------------------------------------------------------- bilesikte toplam sifir
bolum("BILESIK — toplam hacim 0, tek tek bakilmali")
a = Part.makeBox(10, 10, 10)
b = Part.makeBox(10, 10, 10, App.Vector(20, 0, 0)).reversed()
bilesik = Part.Compound([a, b])
kontrol("On kabul: bilesigin TOPLAM hacmi 0", abs(bilesik.Volume) < 1e-6,
        bilesik.Volume)
_koy("Bilesik", bilesik)
r3 = dg.dogrula(doc, ["Bilesik"])
_yaz("       " + r3.metin().replace("\n", "\n       "))
kontrol("toplama bakan bir kontrol kacirirdi — biz yakaladik",
        any(b.tur == "reversed solid" for b in r3.bulgular),
        [str(b) for b in r3.bulgular])

# ----------------------------------------------------------------- acik kabuk
bolum("ACIK KABUK — isValid() bunu da yakalamiyor")
kabuk = Part.Shell(Part.makeBox(10, 10, 10).Faces[:5])
kontrol("On kabul: acik kabuk isValid() True", kabuk.isValid() is True,
        kabuk.isValid())
kontrol("On kabul: isClosed() False", kabuk.isClosed() is False,
        kabuk.isClosed())
_koy("Kabuk", kabuk)
r4 = dg.dogrula(doc, ["Kabuk"])
_yaz("       " + r4.metin().replace("\n", "\n       "))
kontrol("acik kabuk YAKALANDI", any(b.tur == "open shell" for b in r4.bulgular),
        [str(b) for b in r4.bulgular])

# ------------------------------------------------------------ kurt masali yok
bolum("YANLIS ALARM OLMAMALI")
eskiz = doc.addObject("Sketcher::SketchObject", "Eskiz")
doc.recompute()
r5 = dg.dogrula(doc, ["Eskiz"])
kontrol("bos eskiz BULGU uretmiyor", r5.temiz, [str(x) for x in r5.bulgular])
_yaz("       eskiz olcumleri: %s" % r5.olcumler)

# Duzlem/origin gibi seyler de bulgu uretmemeli.
# DIKKAT: kutu BILEREK uzaga konuyor. Varsayilan yerlesim (0,0,0) bu
# belgedeki oteki kutularin TAM UZERINE denk geliyor ve cakisma taramasi
# (dogru bicimde) bunu bulgu sayiyor — testin sorusu o degil.
kutu_p = doc.addObject("Part::Box", "ParametrikKutu")
kutu_p.Placement = App.Placement(App.Vector(400, 400, 400), App.Rotation())
doc.recompute()
r6 = dg.dogrula(doc, ["ParametrikKutu"])
kontrol("parametrik kutu temiz", r6.temiz, [str(x) for x in r6.bulgular])

# -------------------------------------------------------------------- butceler
bolum("butce ve siniralar")
r7 = dg.dogrula(doc, ["Iyi", "Ters", "Kabuk"], azami_nesne=1)
kontrol("nesne siniri uygulandi", r7.bakilan == 1, r7.bakilan)
kontrol("atlanan SOYLENIYOR", any("object limit" in a for a in r7.atlanan),
        r7.atlanan)

r8 = dg.dogrula(doc, ["Iyi", "Ters"], sure_butcesi=-1.0)
kontrol("sure siniri uygulandi", r8.bakilan == 0, r8.bakilan)
kontrol("sure asimi SOYLENIYOR", any("time limit" in a for a in r8.atlanan),
        r8.atlanan)

r9 = dg.dogrula(doc, [])
kontrol("bos listede sessiz", r9.metin() == "", repr(r9.metin()))
r10 = dg.dogrula(doc, ["OlmayanNesne"])
kontrol("olmayan nesne patlatmiyor", r10.temiz and r10.bakilan == 0,
        r10.bakilan)
r11 = dg.dogrula(None, ["Iyi"])
kontrol("belge yoksa patlatmiyor", r11.metin() == "", repr(r11.metin()))

# ------------------------------------------------------------------- izleyici
bolum("izleyici — DEGISEN nesneyi de yakaliyor mu")
ex = CodeExecutor()
ex.oturumu_ayarla("dgtest01")

s = ex.calistir('k = doc.addObject("Part::Box", "Yeni")\nk.Length = 5\n',
                "yeni kutu")
kontrol("calisti", s.basarili, s.hata_izi[-300:])
kontrol("eklenen bulundu", "Yeni" in s.eklenen, s.eklenen)
kontrol("dogrulama kostu", s.dogrulama is not None)
kontrol("dogrulama metni sonuca girdi", "verification:" in s.modele_metin(),
        s.modele_metin()[:300])

# ASIL SINAV: hicbir nesne EKLEMEYEN bir tur. Eski surumde bu turda hicbir
# kontrol kosmuyordu, cunku yalnizca 'eklenen' listesine bakiliyordu.
s2 = ex.calistir('doc.getObject("Yeni").Length = 40\n', "boyut degistir")
kontrol("calisti", s2.basarili, s2.hata_izi[-300:])
kontrol("hicbir nesne EKLENMEDI", s2.eklenen == [], s2.eklenen)
_yaz("       dokunulan: %s" % s2.dokunulan)
kontrol("DEGISEN nesne yine de yakalandi", "Yeni" in s2.dokunulan,
        s2.dokunulan)
kontrol("ve kontrol edildi", s2.dogrulama is not None
        and s2.dogrulama.bakilan >= 1,
        s2.dogrulama.bakilan if s2.dogrulama else None)
kontrol("yeni olcu raporlandi",
        any("40" in o for o in (s2.dogrulama.olcumler if s2.dogrulama else [])),
        s2.dogrulama.olcumler if s2.dogrulama else [])

# Kodun KENDI icinde recompute cagirmasi izleyiciyi bozmamali
s3 = ex.calistir('k = doc.getObject("Yeni")\nk.Width = 7\ndoc.recompute()\n'
                 'k.Height = 9\n', "ara recompute")
kontrol("ara recompute'lu kod calisti", s3.basarili, s3.hata_izi[-300:])
kontrol("ara recompute izleyiciyi bozmadi", "Yeni" in s3.dokunulan,
        s3.dokunulan)

# Gozlemci SIZMAMALI — calistirma bittikten sonra kapali olmali
izl = dg.Izleyici()
izl.bagla()
kontrol("gozlemci baglandi", izl._acik is True)
izl.coz()
kontrol("gozlemci cozuldu", izl._acik is False)
izl.coz()
kontrol("iki kez cozmek patlatmiyor", izl._acik is False)

bolum("hata durumunda dogrulama kosmaz")
s4 = ex.calistir('raise RuntimeError("olsun")\n', "hatali")
kontrol("basarisiz", not s4.basarili)
kontrol("hatali turda dogrulama yok", s4.dogrulama is None)


# ==================================================== CAKISMA (MANTIK 39)
# Kullanicinin sikayeti: "bazen cakismalari anlamiyor". Olculdu
# (LOG/2026-08-26_34ac9988.txt): model UC KAREYE bakip "birbirinin icine
# girmiyor" dedi ve yanildi; ayni cakismayi olcunce buldu — 2.7 mm3.
# Goruntu bunu gosteremezdi (900x640 karede ~4 piksel/mm). O yuzden cevap
# artik OLCUMDE: cakisma_kontrol.
bolum("cakisma_kontrol — sekil turune gore DOGRU hukum")

import Part as _Part
from kedicad.execution import olcum as _olcum

_V = App.Vector
_cd = App.newDocument("CakismaTest")


def _nesne(ad, sekil):
    o = _cd.addObject("Part::Feature", ad)
    o.Shape = sekil
    _cd.recompute()
    return o


def _yuzey(pts):
    return _Part.Face(_Part.makePolygon([_V(*p) for p in pts] + [_V(*pts[0])]))


_A_kati = _Part.makeBox(10, 10, 10)
_DUZLEM = _yuzey([(-10, -10, 0), (10, -10, 0), (10, 10, 0), (-10, 10, 0)])

_haller = [
    # (ad, sekil_a, sekil_b, beklenen)
    ("kati ic ice", _Part.makeBox(10, 10, 10),
     _Part.makeBox(10, 10, 10, _V(5, 0, 0)), "INTERSECTS"),
    # DEGME KUSUR DEGIL: bu projede yelken direge bilerek deger. section()
    # burada 40 mm veriyor — yani section tek basina yaniltir, hacim yanilmaz.
    ("kati yan yana DEGEN", _Part.makeBox(10, 10, 10),
     _Part.makeBox(10, 10, 10, _V(10, 0, 0)), "touching"),
    ("kati uzak", _Part.makeBox(10, 10, 10),
     _Part.makeBox(10, 10, 10, _V(50, 0, 0)), "apart"),
    # Logdaki asil vaka: KALINLIKSIZ yelken. common() hacmi 0 verir,
    # kesisme bir EGRIDIR.
    ("yuzey X gibi kesisen", _DUZLEM,
     _yuzey([(-10, 0, -10), (10, 0, -10), (10, 0, 10), (-10, 0, 10)]),
     "INTERSECTS"),
    ("yuzey KENARI icinden gecen", _DUZLEM,
     _yuzey([(0, 0, 0), (10, 0, 0), (10, 0, 10), (0, 0, 10)]),
     "INTERSECTS"),
    ("yuzey uc uca DEGEN", _DUZLEM,
     _yuzey([(10, -10, 0), (30, -10, 0), (30, 10, 0), (10, 10, 0)]),
     "touching"),
    ("kati icinden gecen yuzey", _A_kati,
     _yuzey([(-5, 5, -5), (15, 5, -5), (15, 5, 15), (-5, 5, 15)]),
     "INTERSECTS"),
    ("katinin YUZUNE yatan yuzey", _A_kati,
     _yuzey([(0, 10, 0), (10, 10, 0), (10, 10, 10), (0, 10, 10)]),
     "touching"),
]

for _i, (_ad, _s1, _s2, _bek) in enumerate(_haller):
    _a = _nesne("CA%d" % _i, _s1)
    _b = _nesne("CB%d" % _i, _s2)
    _d = _olcum._cift_olc(_a, _b)
    kontrol("cakisma: %s -> %s" % (_ad, _bek), _d["hukum"] == _bek,
            "%s (hacim=%.3f alan=%.3f kesit=%.3f mesafe=%.4f)"
            % (_d["hukum"], _d["hacim"], _d.get("ortak_alan", 0),
               _d["kesit_uzunluk"], _d["mesafe"]))

# ON KABUL: section() tek basina kullanilsaydi "degen" hali de gecis
# sayilirdi. Yanlis testin dogru sonuc vermedigi burada kaniti duruyor.
# Uzakta kuruluyor: yukaridaki hal nesneleri (CA*/CB*) orijinde duruyor ve
# orada kurulan her kutu GERCEKTEN onlarin icinden gecer — tarama bunu
# dogru bicimde bulgu sayar, ama bu bolumun sorusu o degil.
_degen_a = _nesne("OnKabulA", _Part.makeBox(10, 10, 10, _V(600, 0, 0)))
_degen_b = _nesne("OnKabulB", _Part.makeBox(10, 10, 10, _V(610, 0, 0)))
_dd = _olcum._cift_olc(_degen_a, _degen_b)
_kesit = _degen_a.Shape.section(_degen_b.Shape)
kontrol("ON KABUL: degen kati ciftinde section GERCEKTEN uzunluk veriyor",
        sum(e.Length for e in _kesit.Edges) > 1.0)
kontrol("...ama hukum yine de 'touching'", _dd["hukum"] == "touching",
        _dd["hukum"])

bolum("cakisma_kontrol — toplu tarama ve raporu")
_r = _olcum.cakisma_kontrol(_degen_a, _degen_b, yaz=False)
kontrol("degme raporda GECIS diye gecmiyor", not _r["gecisler"],
        _r["gecisler"])
kontrol("iki nesne sorulunca CEVAP satiri yaziliyor",
        "touching (0 mm) — does NOT pass through" in _r["satir"], _r["satir"])
_gecen_a = _nesne("GecenA", _Part.makeBox(20, 20, 20, _V(200, 200, 0)))
_gecen_b = _nesne("GecenB", _Part.makeBox(20, 20, 20, _V(210, 200, 0)))
_r2 = _olcum.cakisma_kontrol(_gecen_a, _gecen_b, yaz=False)
kontrol("gecis yakalandi", len(_r2["gecisler"]) == 1, _r2["satir"])
kontrol("gecis satirinda HACIM yaziyor",
        "mm3" in _r2["satir"], _r2["satir"])
kontrol("tek nesneyle cagirinca uyariyor",
        "at least two objects"
        in _olcum.cakisma_kontrol(_gecen_a, yaz=False).get("satir", ""),
        _olcum.cakisma_kontrol(_gecen_a, yaz=False).get("satir", ""))

# BOOLEAN GIRDISI YANLIS ALARM URETMEMELI. Part::Cut'in Base/Tool nesneleri
# belgede durur ve sonucla tamamen ust uste biner (olculdu:
# Kesilmis.OutList = [A, B]). Bunu kusur diye raporlamak MANTIK 32'deki
# tekrarlanan yanlis alarmin aynisi olurdu.
_bk_a = _cd.addObject("Part::Box", "BoolA")
_bk_b = _cd.addObject("Part::Box", "BoolB")
_bk_a.Placement = App.Placement(App.Vector(500, 0, 0), App.Rotation())
_bk_b.Placement = App.Placement(App.Vector(505, 0, 0), App.Rotation())
_kes = _cd.addObject("Part::Cut", "Kesilmis")
_kes.Base, _kes.Tool = _bk_a, _bk_b
_cd.recompute()
kontrol("ON KABUL: boolean girdisi sonucla GERCEKTEN ust uste",
        _olcum._bbox_kesisiyor_mu(_kes, _bk_a))
kontrol("akrabalik goruluyor", dg._akraba_mi(_kes, _bk_a))
_rap_bool = dg.dogrula(_cd, ["Kesilmis"])
kontrol("boolean girdisi cakisma BULGUSU uretmiyor",
        not any("intersects" in str(b) for b in _rap_bool.bulgular),
        [str(b) for b in _rap_bool.bulgular])

# BBOX ON ELEMESI: uzak ciftler boolean'a hic girmemeli, yoksa 52 nesnelik
# bir belgede 1326 cift OCC cagrisi demek (olculdu: 0.33 sn).
_uzak = _nesne("Uzak", _Part.makeBox(10, 10, 10, _V(900, 900, 900)))
kontrol("bbox on elemesi uzak cifti eliyor",
        not _olcum._bbox_kesisiyor_mu(_gecen_a, _uzak))
kontrol("bbox on elemesi kesisen cifti ELEMIYOR",
        _olcum._bbox_kesisiyor_mu(_gecen_a, _gecen_b))

bolum("dogrulama otomatik cakisma taramasi — host soyluyor")
# Model sormayi unutsa bile host olcup raporluyor: modelin kacirdigi tek
# kusur turu buydu.
_rap = dg.dogrula(_cd, ["GecenA"])
kontrol("cakisma kontrolu KOSAN listesinde",
        any("overlap" in k for k in _rap.kosan), _rap.kosan)
kontrol("gecis BULGU olarak raporlandi",
        any("intersects" in str(b) for b in _rap.bulgular),
        [str(b) for b in _rap.bulgular])
kontrol("bulguda karsi nesnenin adi var",
        any("GecenB" in str(b) for b in _rap.bulgular),
        [str(b) for b in _rap.bulgular])

# DEGME bulgu DEGIL — MANTIK 32'deki 31 kez tekrarlanan yanlis alarma
# donmemek icin kullanicinin verdigi karar.
_rap2 = dg.dogrula(_cd, ["OnKabulA"])
kontrol("DEGME bulgu sayilmiyor",
        not any("intersects" in str(b) for b in _rap2.bulgular),
        [str(b) for b in _rap2.bulgular])

# TEKRAR EDEN BULGU TEK SATIRDA TOPLANIYOR (MANTIK 32/33.4: ayni satirin 31
# kez tekrarlanmasi hem ciktiyi hem baglami doldurmustu). Orijinde ust uste
# duran hal nesneleri bunu dogal olarak uretiyor.
_yigin = _cd.addObject("Part::Box", "Yigin")
_yigin.Length = _yigin.Width = _yigin.Height = 30
_cd.recompute()
_rap3 = dg.dogrula(_cd, ["Yigin"])
_gecis_satirlari = [str(b) for b in _rap3.bulgular if "intersects" in str(b)]
_yaz("       yiginda bulgu satiri: %d" % len(_gecis_satirlari))
kontrol("cok sayida gecis tek satirda TOPLANIYOR",
        len(_gecis_satirlari) <= dg.CAKISMA_AZAMI_SATIR + 1,
        _gecis_satirlari)
kontrol("toplama satiri kac cift oldugunu SOYLUYOR",
        any("pairs" in s for s in _gecis_satirlari), _gecis_satirlari)

# Hiz: kullanicinin sarti "yavaslatmiyorsa ekleyelim".
import time as _time

_t0 = _time.time()
dg.dogrula(_cd, ["GecenA"])
_sure = _time.time() - _t0
_yaz("       cakisma taramasi dahil dogrulama: %.3f sn (%d nesnelik belge)"
     % (_sure, len(_cd.Objects)))
kontrol("tarama turu yavaslatmiyor (< 0.3 sn)", _sure < 0.3, _sure)

bolum("cakisma ve mesafe BELGE koordinatinda (Part/Body konumu)")
# OLCULEN SENARYO (2026-12-14): 20 mm arayla duran iki govdenin uclari bes
# kez "FULLY BURIED" dendi; Part icinde 5 mm giren kutulara "85 mm" dendi.
_kd = App.newDocument("KonumTest")


def _partli(ad, part_x, kutu_x, tip="Part::Box"):
    _p = _kd.addObject("App::Part", "P" + ad)
    _p.Placement = App.Placement(_V(part_x, 0, 0), App.Rotation())
    _k = _kd.addObject(tip, ad)
    if tip == "Mesh::Feature":
        import Mesh as _M
        _k.Mesh = _M.createBox(10, 10, 10)
    _p.addObject(_k)
    _k.Placement = App.Placement(_V(kutu_x, 0, 0), App.Rotation())
    return _k


def _govde(ad, x):
    _b = _kd.addObject("PartDesign::Body", ad)
    _f = _b.newObject("PartDesign::AdditiveBox", ad + "Kutu")
    _f.Length = _f.Width = _f.Height = 10
    _b.Placement = App.Placement(_V(x, 200, 0), App.Rotation())
    return _b, _f


_pa, _pb = _partli("PA", 0, 0), _partli("PB", 100, -95)
_g1, _f1 = _govde("G1", 0)
_g2, _f2 = _govde("G2", 30)
_kd.recompute()
_d = _olcum._cift_olc(_pa, _pb)
kontrol("Part icinde giren kutular yakalandi (500 mm3)",
        _d["gecis"] and abs(_d["hacim"] - 500) < 1e-3, _d["satir"])
kontrol("bbox on elemesi de onlari ELEMIYOR",
        _olcum._bbox_kesisiyor_mu(_pa, _pb))
kontrol("mesafe 0", _olcum.mesafe(_pa, _pb, yaz=False)["mesafe"] < 1e-7)
kontrol("olcmek nesnenin KONUMUNU degistirmiyor",
        abs(_pb.Shape.BoundBox.XMin + 95) < 1e-6
        and abs(_pb.Placement.Base.x + 95) < 1e-9
        and abs(_pb.getParentGeoFeatureGroup().Placement.Base.x - 100) < 1e-9,
        (_pb.Shape.BoundBox, _pb.Placement))
_d = _olcum._cift_olc(_f1, _f2)
kontrol("ayri govdelerin ozellikleri 20 mm uzak",
        not _d["gecis"] and abs(_d["mesafe"] - 20) < 1e-6, _d["satir"])
_rk = dg.dogrula(_kd, ["G2", "G2Kutu"])
kontrol("host taramasi yanlis alarm vermiyor",
        not any("intersects" in str(b) for b in _rk.bulgular),
        [str(b) for b in _rk.bulgular])
kontrol("govde kendi ucuyla cakismiyor (belge taramasi)",
        len(_olcum.cakisma_kontrol(yaz=False)["gecisler"]) == 1,
        _olcum.cakisma_kontrol(yaz=False)["satir"])
kontrol("odak govdenin ICINDEKI ozellikken de",
        not _olcum.cakisma_kontrol(odak=_f1, yaz=False)["gecisler"],
        _olcum.cakisma_kontrol(odak=_f1, yaz=False)["satir"])
_g2.Placement = App.Placement(_V(8, 200, 0), App.Rotation())
_kd.recompute()
_olcum.bildirilen_gecisleri_sifirla()
_rk = dg.dogrula(_kd, ["G2Kutu"])
_kb = [str(b) for b in _rk.bulgular if "intersects" in str(b)]
kontrol("govdeler GERCEKTEN girince TEK bulgu, govde adiyla",
        len(_kb) == 1 and "200 mm3" in _kb[0] and "Kutu" not in _kb[0], _kb)
_m1 = _partli("M1", 0, 400, "Mesh::Feature")
_m2 = _partli("M2", 50, 400, "Mesh::Feature")
_kd.recompute()
kontrol("mesh'te de Part konumu katiliyor",
        abs(_olcum.mesafe(_m1, _m2, yaz=False)["mesafe"] - 40) < 1e-3,
        _olcum.mesafe(_m1, _m2, yaz=False))
App.closeDocument(_kd.Name)

bolum("katman kurali — dogrulama.py Qt gormemeli")
_kaynak = os.path.join(KOK, "kedicad", "execution", "dogrulama.py")
with open(_kaynak, encoding="utf-8") as f:
    _satirlar = [x.strip() for x in f
                 if x.strip().startswith(("import ", "from "))]
kontrol("Qt/PySide import yok",
        not any("PySide" in x or "Qt" in x for x in _satirlar), _satirlar)

# ======================================================================
bolum("tuketilmis nesne — kesme tabani bulgu degildir")
# OLCULDU (LOG/2026-08-27_9564dc71.txt): cakisma raporundaki 813 bulgu
# satirinin 627'si (%77) boyle nesnelerdi. Kesme tabani sonucuyla elbette
# cakisir; bunu kusur diye raporlamak MANTIK 32'deki yanlis alarmi geri
# getiriyordu.
from kedicad.execution import kesif as _ks
from kedicad.execution import olcum as _ol

_td = App.newDocument("TuketilmisNS")
_dis = _td.addObject("Part::Box", "Dis")
_dis.Length = _dis.Width = _dis.Height = 20
_ic = _td.addObject("Part::Box", "Ic")
_ic.Length = _ic.Width = _ic.Height = 10
_ic.Placement.Base = App.Vector(5, 5, 5)
_kesim = _td.addObject("Part::Cut", "Kesim")
_kesim.Base = _dis
_kesim.Tool = _ic
_td.recompute()
# FreeCAD kesme tabanlarini gizler; emin olmak icin biz de kapatiyoruz
# (baska surumde varsayilan degisebilir, test surume bagli kalmasin).
_dis.Visibility = False
_ic.Visibility = False

kontrol("kesme tabani tuketilmis sayiliyor", _ks.tuketilmis_mi(_dis))
kontrol("kesme takimi tuketilmis sayiliyor", _ks.tuketilmis_mi(_ic))
kontrol("sonuc nesnesi tuketilmis DEGIL", not _ks.tuketilmis_mi(_kesim))

# GORUNUR bir ayna kaynagi tuketilmis DEGILDIR. Ilk uygulama yalnizca
# "baskasi bana referans veriyor mu" diye bakiyordu ve gercek belgede
# `KapiKolu`yu elemisti — o bir Mirroring kaynagi ama ekranda duruyor.
_kol = _td.addObject("Part::Box", "Kol")
_kol.Length = 4; _kol.Width = 2; _kol.Height = 2
_kol.Placement.Base = App.Vector(0, 30, 0)
_ayna = _td.addObject("Part::Mirroring", "KolAyna")
_ayna.Source = _kol
_ayna.Normal = App.Vector(0, 1, 0)
_td.recompute()
kontrol("GORUNUR ayna kaynagi tuketilmis DEGIL",
        not _ks.tuketilmis_mi(_kol), _kol.Visibility)
_kol.Visibility = False
kontrol("GIZLENMIS ayna kaynagi tuketilmis sayiliyor",
        _ks.tuketilmis_mi(_kol))
_kol.Visibility = True

# Yalniz duran, kimsenin hammaddesi olmayan gizli parca da elenmemeli:
# kullanici gecici olarak gizlemis olabilir.
_yalniz = _td.addObject("Part::Box", "Yalniz")
_yalniz.Visibility = False
_td.recompute()
kontrol("gizli ama kimsenin hammaddesi degil -> elenmez",
        not _ks.tuketilmis_mi(_yalniz))

bolum("cakisma_kontrol — eleme ve odak")
_td.recompute()
App.setActiveDocument(_td.Name)
_s = _ol.cakisma_kontrol(yaz=False)
_adlar = " ".join(d["satir"] for d in _s["gecisler"])
kontrol("argumansiz taramada kesme tabani GECMIYOR",
        "Dis" not in _adlar and "Ic x" not in _adlar, _adlar)
kontrol("basligi kac nesnenin elendigini SOYLUYOR",
        "left out" in _s["satir"], _s["satir"].splitlines()[0])

# ACIKCA sorulan cift elenmez: model neyi sorduysa cevabini alir.
_s2 = _ol.cakisma_kontrol(_kesim, _dis, yaz=False)
kontrol("acik liste verilince eleme YOK", _s2["bakilan_cift"] == 1,
        _s2["bakilan_cift"])
kontrol("acik listede tuketilmis cift de olculuyor",
        len(_s2["gecisler"]) == 1, _s2["satir"])

# ODAK: cift sayisi n(n-1)/2 degil n-1 olmali.
_c1 = _td.addObject("Part::Box", "C1")
_c2 = _td.addObject("Part::Box", "C2")
_c2.Placement.Base = App.Vector(100, 0, 0)
_c3 = _td.addObject("Part::Box", "C3")
_c3.Placement.Base = App.Vector(200, 0, 0)
_td.recompute()
_tam = _ol.cakisma_kontrol(yaz=False)
_odakli = _ol.cakisma_kontrol(odak=_kesim, yaz=False)
_yaz("       tam tarama %d cift | odakli %d cift"
     % (_tam["toplam_cift"], _odakli["toplam_cift"]))
kontrol("odak cift sayisini dusuruyor",
        _odakli["toplam_cift"] < _tam["toplam_cift"],
        (_tam["toplam_cift"], _odakli["toplam_cift"]))
kontrol("odakli ciftlerin HEPSI odagi iceriyor",
        all("Kesim" in d["satir"] for d in _odakli["ciftler"]),
        [d["satir"] for d in _odakli["ciftler"]])
kontrol("baslikta odagin adi geciyor", "focus Kesim" in _odakli["satir"],
        _odakli["satir"].splitlines()[0])

# Odak nesnesinin KENDISI tuketilmis olsa bile elenmez — sorulan odur.
_od = _ol.cakisma_kontrol(odak=_dis, yaz=False)
kontrol("tuketilmis nesne ODAK olarak sorulursa olculuyor",
        _od["toplam_cift"] > 0, _od["satir"].splitlines()[0])

bolum("otomatik tarama tuketilmisi bulgu saymiyor")
# Part::Cut yapan bir tur UC nesneye birden dokunur: sonuc, taban, takim.
# Taban sonucun "icinden geciyor" gorunur; bu bulgu degildir.
_rp = dg.dogrula(_td, ["Kesim", "Dis", "Ic"])
_bulgu = " ".join(str(b) for b in (getattr(_rp, "bulgular", []) or []))
kontrol("kesme tabani Dis bulgu olarak raporlanmiyor",
        "'Dis'" not in _bulgu and "(Dis ile)" not in _bulgu, _bulgu[:300])
kontrol("kesme takimi Ic bulgu olarak raporlanmiyor",
        "'Ic'" not in _bulgu and "(Ic ile)" not in _bulgu, _bulgu[:300])
kontrol("kosan satiri elemeyi soyluyor",
        any("cut bases" in s for s in _rp.kosan),
        [s for s in _rp.kosan if "overlap" in s])


# ==========================================================================
# SAGLIK ve SIMETRI (PLAN S8 — B grubu)
# ==========================================================================
# Kisa tutuldu: kullanicinin sozu "testleri yap ama cok da yapma, elle test
# edecegim". Burada yalnizca SAYIYLA kanitlanabilen cekirdek var.

bolum("saglik — on kabul: isValid tek basina yetmiyor")
# Bu dosyanin basligindaki olcumun ta kendisi. `saglik` yalnizca isValid'e
# dayansaydi degersiz olurdu; once onun yetmedigini gosteriyoruz.
_sd = App.newDocument("SaglikNS")
_kabuk = Part.Shell(Part.makeBox(10, 10, 10).Faces[:5])   # bir yuzu eksik
kontrol("ON KABUL: acik kabuk isValid()'i GECIYOR", _kabuk.isValid(),
        (_kabuk.isValid(), len(_kabuk.Faces)))

_ak = _sd.addObject("Part::Feature", "AcikKabuk")
_ak.Shape = _kabuk
_sag = _sd.addObject("Part::Box", "Saglam")
_sag.Length, _sag.Width, _sag.Height = 40, 20, 10
_sd.recompute()

_r = _ol.saglik(_ak, yaz=False)
kontrol("saglik acik kabugu KUSUR sayiyor ('KATI YOK')",
        len(_r["kusurlu"]) == 1 and "NO SOLID" in _r["satir"], _r["satir"])
_r = _ol.saglik(_sag, yaz=False)
kontrol("saglam kutu temiz",
        not _r["kusurlu"] and "NO DEFECTS" in _r["satir"], _r["satir"])

bolum("saglik — birden cok kati KUSUR degil, BILGI")
# Model gunlukte `len(Solids) != 1` yaziyordu; oldugu gibi kusur saysaydik
# bilesik sekillerde yanlis alarm uretirdik.
_bl = _sd.addObject("Part::Feature", "IkiKati")
_bl.Shape = Part.makeCompound([Part.makeBox(5, 5, 5),
                               Part.makeBox(5, 5, 5, App.Vector(20, 0, 0))])
_sd.recompute()
_r = _ol.saglik(_bl, yaz=False)
kontrol("iki katili sekil kusurlu DEGIL ama '2 ayri kati' deniyor",
        not _r["kusurlu"] and "2 separate solids" in _r["satir"], _r["satir"])

bolum("saglik — argumansiz cagri tum belgeyi tariyor")
_r = _ol.saglik(yaz=False)
_adlar = [k["ad"] for k in _r["nesneler"]]
kontrol("belgedeki nesneler taraniyor",
        "Saglam" in _adlar and "AcikKabuk" in _adlar, _adlar)
kontrol("acik kabuk yine kusurlu",
        any(k["ad"] == "AcikKabuk" for k in _r["kusurlu"]), _r["satir"])

bolum("saglik — YUZU OLMAYAN SEKIL kusur degil (LOG/2026-08-31_ed2bc86b)")
# Uretimde cikan gurultu: `KUSUR Origin001: KATI YOK`. O nesne bir datum
# NOKTASIYDI (App::Point, Shape=Vertex) — katisi olmamasi normal. Yuzu
# olmayan sekle kati testi uygulamak kategori hatasi, ve kusur raporunu
# gurultuyle doldurmak gercek kusurlari degersizlestirir (§32).
import Part as _Part                                             # noqa: E402

_nk = _sd.addObject("Part::Feature", "TelNokta")
_nk.Shape = _Part.Vertex(_Part.Point(App.Vector(0, 0, 0)))
_sd.recompute()
kontrol("ON KABUL: nokta seklinin YUZU ve KATISI yok",
        len(_nk.Shape.Faces) == 0 and len(_nk.Shape.Solids) == 0)
_r = _ol.saglik(_nk, yaz=False)
kontrol("yuzu olmayan sekil KUSUR sayilmiyor", not _r["kusurlu"], _r["satir"])
kontrol("neden bakilmadigi SOYLENIYOR (sessizce atlanmiyor)",
        "solid tests not applied" in _r["satir"], _r["satir"])
_r = _ol.saglik(yaz=False)
kontrol("iskele elenirken GERCEK is elenmiyor",
        "Saglam" in [k["ad"] for k in _r["nesneler"]])
_sd.removeObject("TelNokta")
_sd.recompute()

# Kesif tarafi: datum tipleri hic listeye girmemeli. Gercek App::Point
# nesnesi bassiz ortamda uretilemiyor, tip suzgeci ise yalnizca TypeId'ye
# bakiyor — sinanan sey tam olarak o suzgec.
from kedicad.execution import kesif as _kesif                      # noqa: E402


class _SahteTip:
    def __init__(self, t):
        self.TypeId = t


for _t in ("App::Point", "App::Plane", "App::Line", "App::Origin"):
    kontrol("kesif '%s' tipini eliyor" % _t,
            _kesif._atlanir_mi(_SahteTip(_t)))
kontrol("kesif gercek parcayi ELEMIYOR",
        not _kesif._atlanir_mi(_SahteTip("Part::Box")))

bolum("saglik — mesh AYRI testlerden geciyor")
import Mesh as _Mesh
_kose, _uc = Part.makeBox(10, 10, 10).tessellate(0.5)
_km = _sd.addObject("Mesh::Feature", "KapaliMesh")
_km.Mesh = _Mesh.Mesh([[_kose[i] for i in u] for u in _uc])
_delik = _Mesh.Mesh(_km.Mesh)
_delik.removeFacets([0])                      # bir ucgen eksik -> acik
_dm = _sd.addObject("Mesh::Feature", "DelikMesh")
_dm.Mesh = _delik
_sd.recompute()
kontrol("kapali mesh temiz", not _ol.saglik(_km, yaz=False)["kusurlu"])
_r = _ol.saglik(_dm, yaz=False)
kontrol("delikli mesh 'KAPALI KATI DEGIL' diyor",
        len(_r["kusurlu"]) == 1 and "NOT A CLOSED SOLID" in _r["satir"],
        _r["satir"])

bolum("simetri — bilinen cevapli kati")
# ELLE HESAP: kutudan TEK tarafta 6x6x6 ceb kesiliyor.
#   ceb 216 mm3, govde 8000-216 = 7784
#   simetrik fark = 216 (fazlalik) + 216 (eksiklik) = 432
#   oran = 432 / 7784 = %5.55
_as = _sd.addObject("Part::Feature", "Asim")
_as.Shape = Part.makeBox(40, 20, 10).cut(
    Part.makeBox(6, 6, 6, App.Vector(30, 7, 4)))
_sd.recompute()
_r = _ol.simetri(_as, "x", yaz=False)
_x = _r["eksenler"]["x"]
kontrol("x ekseninde ASIMETRIK", _x["hukum"] == "ASYMMETRIC", _r["satir"])
kontrol("ayna duzlemi bbox ortasi (x=20)", abs(_x["merkez"] - 20.0) < 1e-9,
        _x["merkez"])
kontrol("fark hacmi ELLE HESAPLA ayni (432 mm3)",
        abs(_x["fark"] - 432.0) < 1.0, _x["fark"])
kontrol("fark BOLGESI asimetrinin gercek yerini gosteriyor (x 30..36)",
        "difference region" in _r["satir"]
        and any(abs(b.XMax - 36.0) < 0.5 for b in _x["kutular"]),
        [(b.XMin, b.XMax) for b in _x["kutular"]])

bolum("simetri — gercekten simetrik olan temiz cikiyor")
_sm = _sd.addObject("Part::Feature", "Sim")
_sm.Shape = Part.makeBox(40, 20, 10).cut(
    Part.makeBox(6, 6, 6, App.Vector(30, 7, 2))).cut(
    Part.makeBox(6, 6, 6, App.Vector(4, 7, 2)))
_sd.recompute()
kontrol("iki taraftan esit kesilen parca x'te simetrik",
        _ol.simetri(_sm, "x", yaz=False)["eksenler"]["x"]["hukum"]
        == "symmetric")

bolum("simetri — eksen verilmezse UCU birden, mesh nokta bulutuyla")
_r = _ol.simetri(_as, yaz=False)
kontrol("uc eksen de olculdu ve y simetrik cikti",
        set(_r["eksenler"]) == {"x", "y", "z"}
        and _r["eksenler"]["y"]["hukum"] == "symmetric", _r["satir"])
_mx = _ol.simetri(_km, "x", yaz=False)["eksenler"]["x"]
kontrol("mesh'te nokta yontemi kullanildi ve kup simetrik",
        _mx.get("yontem") == "points" and _mx["hukum"] == "symmetric", _mx)

# --------------------------------------------------------------------------
bolum("cakisma — blogun kendi ciktisi ile tarama TEKRARLANMIYOR")
# OLCULDU (LOG/2026-08-31_f5a6a5ac.txt): model her parcadan sonra
# `cakisma_kontrol(odak=...)` cagiriyordu; ARDINDAN tarama ayni ciftleri
# BULGU olarak bir daha yaziyordu. Tek blokta ~950 karakter, 52 blogun
# cogunda, ve baglam 788k'ya cikmisti. Ustelik ayni bulguyu iki cumleyle
# okuyan model onu iki AYRI sorun sanabiliyor.
_dd = App.newDocument("CakismaTekrar")
_da = _dd.addObject("Part::Box", "TekA")
_db = _dd.addObject("Part::Box", "TekB")
_db.Placement.Base.x = 5.0
_dd.recompute()

# 1) Kayit BOSKEN tarama bulguyu yazar — bastirma varsayilan degil.
_ol.bildirilen_gecisleri_sifirla()
_t1 = dg.dogrula(_dd, ["TekA"])
kontrol("kayit bosken gecis BULGU olarak yaziliyor",
        any("intersects" in str(b) for b in _t1.bulgular),
        [str(b) for b in _t1.bulgular])

# 2) `yaz=True` cagrisi cifti kaydeder; ayni tarama artik tekrarlamaz.
_ol.bildirilen_gecisleri_sifirla()
_ol.cakisma_kontrol(_da, _db)                      # yaz=True: modele gitti
kontrol("yazdirilan cift kayda girdi",
        _ol.gecis_bildirildi_mi("TekA", "TekB"))
kontrol("sira onemsiz — anahtar sirali",
        _ol.gecis_bildirildi_mi("TekB", "TekA"))
_t2 = dg.dogrula(_dd, ["TekA"])
kontrol("bildirilen gecis BULGU olarak tekrarlanmiyor",
        not any("intersects" in str(b) for b in _t2.bulgular),
        [str(b) for b in _t2.bulgular])
# DURUSTLUK: bastirilan sey sessiz kalmaz, yoksa model "tarama temiz cikti"
# sanar. Bu, projedeki "olcemedigini soyle" kuralinin aynisi.
kontrol("bastirma olcum satirinda soyleniyor",
        any("already written" in o for o in _t2.olcumler), _t2.olcumler)
kontrol("yanlis 'icinden gecen yok' hukmu verilmiyor",
        not any("none intersect" in o for o in _t2.olcumler), _t2.olcumler)

# 3) `yaz=False` KAYDETMEZ. O cagri hicbir sey yazdirmaz (gorsel yolu onu
#    boyle kullaniyor); bastirilirsa bulgu gercekten kaybolurdu.
_ol.bildirilen_gecisleri_sifirla()
_ol.cakisma_kontrol(_da, _db, yaz=False)
kontrol("yaz=False cifti kaydetmiyor",
        not _ol.gecis_bildirildi_mi("TekA", "TekB"))
_t3 = dg.dogrula(_dd, ["TekA"])
kontrol("yaz=False sonrasi bulgu duruyor",
        any("intersects" in str(b) for b in _t3.bulgular),
        [str(b) for b in _t3.bulgular])

# 4) BASKA bir cift bastirilmaz: kayit ciftin kendisine bagli, genel bir
#    "cakisma susturma" degil.
_dc = _dd.addObject("Part::Box", "TekC")
_dc.Placement.Base.y = 5.0
_dd.recompute()
_ol.bildirilen_gecisleri_sifirla()
_ol.cakisma_kontrol(_da, _db)
_t4 = dg.dogrula(_dd, ["TekC"])
kontrol("kaydedilmemis cift hala bulgu",
        any("TekC" in str(b) for b in _t4.bulgular),
        [str(b) for b in _t4.bulgular])
_ol.bildirilen_gecisleri_sifirla()
App.closeDocument(_dd.Name)

# ---------------------------------------------------------------------------
bolum("grup PARCA DEGILDIR — cocugunun cakismasini tekrarlamaz")
# OLCULDU (LOG/2026-09-04_92416f9e.txt, satir 2912-2914): `REF_Cihaz` bir
# App::DocumentObjectGroup'tu ve FreeCAD ona cocuklarinin BILESIGINI `.Shape`
# olarak veriyor. Uc BULGU satirinin ikisi yankiydi. Sentetik olcum: bulgu
# 2 -> 1, olcum satiri 4 -> 3, bakilan nesne 4 -> 3.
_gd = App.newDocument("GrupYanki")
_gg = _gd.addObject("App::DocumentObjectGroup", "GRUP")
_gp = _gd.addObject("Part::Box", "Panel")
_gp.Length, _gp.Width, _gp.Height = 480.0, 5.0, 126.0
_gp.Placement.Base = App.Vector(-22.5, -5.0, 0.0)
_gg.addObject(_gp)
_gw = _gd.addObject("Part::Box", "Duvar")
_gw.Length, _gw.Width, _gw.Height = 4.0, 50.0, 126.0
_gw.Placement.Base = App.Vector(-4.0, -5.0, 0.0)
_gd.recompute()

# On kabul: grubun GERCEKTEN sekli var ve cocugunun bilesigi. Bu dogru
# degilse asagidaki testler bosuna kosar.
kontrol("on kabul: grubun Shape'i var",
        _ol._sekil_al(_gg) is not None)
kontrol("on kabul: grup hacmi = cocugunun hacmi",
        abs(_gg.Shape.Volume - _gp.Shape.Volume) < 1e-6,
        (_gg.Shape.Volume, _gp.Shape.Volume))

_ol.bildirilen_gecisleri_sifirla()
_gr = dg.dogrula(_gd, ["GRUP", "Panel", "Duvar"])
_gb = [str(b) for b in _gr.bulgular]
kontrol("cakisma bulgusu TEK", len(_gb) == 1, _gb)
kontrol("bulgu cocugun adiyla", any("Panel" in b for b in _gb), _gb)
kontrol("grup adiyla bulgu YOK", not any("GRUP" in b for b in _gb), _gb)
kontrol("grup olcum satirinda da yok",
        not any(m.startswith("GRUP:") for m in _gr.olcumler), _gr.olcumler)
kontrol("cocuk olcum satirinda var",
        any(m.startswith("Panel:") for m in _gr.olcumler), _gr.olcumler)
kontrol("grup nesne kotasindan slot yemiyor", _gr.bakilan == 2, _gr.bakilan)

# Grup ELENIRKEN cocuklar elenmiyor: kapsam daralmadi.
kontrol("Duvar hala olculuyor",
        any(m.startswith("Duvar:") for m in _gr.olcumler), _gr.olcumler)

# App::Part de ayni sinifta (kesif._ATLANAN).
kontrol("App::Part de eleniyor",
        _ks._atlanir_mi(_gd.addObject("App::Part", "Kap")))
App.closeDocument(_gd.Name)

App.closeDocument(_sd.Name)
# ------------------------------------------- heykel dersleri (2026-12-16, MANTIK 58)
bolum("govde KATLANIYOR — ozellikler tek tek olculmuyor")
# Olculen: kuleye tek ozellik eklenince ~70 ozellik "dokunulmus" sayildi,
# her biri govdenin AYNI seklini tekrar kontrol etti, sure ve satir yedi.
_hd = App.newDocument("HeykelDersleri")
_hb = _hd.addObject("PartDesign::Body", "Govde")
_hoz = []
for _i in range(5):
    _f = _hd.addObject("PartDesign::AdditiveBox", "Kat%d" % _i)
    _hb.addObject(_f)
    _f.Length, _f.Width, _f.Height = 10, 10, 2
    _f.Placement = App.Placement(App.Vector(0, 0, 2 * _i), App.Rotation())
    _hoz.append(_f.Name)
_hd.recompute()
_hr = dg.dogrula(_hd, _hoz)
_yaz("       " + _hr.metin().replace("\n", "\n       "))
kontrol("5 ozellik -> TEK kontrol (govde)", _hr.bakilan == 1, _hr.bakilan)
kontrol("govde olcum satiri var",
        any(o.startswith("Govde: solids=1") for o in _hr.olcumler), _hr.olcumler)
kontrol("ozellik basina olcum satiri YOK",
        not any(o.startswith("Kat") for o in _hr.olcumler), _hr.olcumler)
kontrol("saglam govdede bulgu yok", _hr.temiz, [str(b) for b in _hr.bulgular])

bolum("bozuk ozellik ADIYLA soyleniyor")
# Profili olmayan Pad hesaplanamaz (State Invalid). Sifir boylu kutu
# denendi: 1.1'de Up-to-date kaliyor, hata vermiyor.
_bozuk = _hd.addObject("PartDesign::Pad", "ProfilsizPad")
_hb.addObject(_bozuk)
_hd.recompute()
_yaz("       ProfilsizPad State: %s" % list(_bozuk.State))
if "Invalid" in _bozuk.State or "Error" in _bozuk.State:
    _hr2 = dg.dogrula(_hd, ["ProfilsizPad"])
    _yaz("       " + " | ".join(str(b) for b in _hr2.bulgular))
    kontrol("bozuk ozellik 'feature failed' bulgusu",
            any(b.tur == "feature failed" and b.nesne == "ProfilsizPad"
                for b in _hr2.bulgular), [str(b) for b in _hr2.bulgular])
else:
    _yaz("       ATLANDI: profilsiz Pad bu surumde Invalid olmadi")
_hb.removeObject(_bozuk)
_hd.removeObject("ProfilsizPad")
_hd.recompute()

# Olculen (6204 -> 6205, 2026-12-23): kafesi kesen Part::Cut hesaplanamadi,
# eski sekliyle kaldi; Body disinda oldugu icin AI'a hicbir sey soylenmedi.
bolum("govde DISINDAKI bozuk ozellik de soyleniyor")
from kedicad.execution.executor import CodeExecutor as _CE
_pd = App.newDocument("PartBozuk")
_pd.UndoMode = 1
App.setActiveDocument(_pd.Name)
_pe = _CE()
_pe.oturumu_ayarla("partbozuk")
_ps = _pe.calistir(
    "k = doc.addObject('Part::Box', 'Kutu')\n"
    "k.Length = k.Width = k.Height = 20\ndoc.recompute()\n"
    "f = doc.addObject('Part::Fillet', 'Radyus')\n"
    "f.Base = k; f.Edges = [(1, 8.0, 8.0)]\ndoc.recompute()", "kur")
kontrol("saglam kurulumda 'feature failed' yok", _ps.basarili and not any(
    b.tur == "feature failed" for b in _ps.dogrulama.bulgular), _ps.ozet)
_ps = _pe.calistir("k = doc.getObject('Kutu'); k.Length = 5; k.Width = 5\n"
                   "doc.recompute()", "girdiyi kucult")
_pb = [b for b in _ps.dogrulama.bulgular if b.tur == "feature failed"]
kontrol("yalniz girdisi degisen bozuk Part ozelligi bulgu",
        [b.nesne for b in _pb] == ["Radyus"], [str(b) for b in _pb])
kontrol("eski seklin gorundugunu soyluyor",
        _pb and "BEFORE the failure" in str(_pb[0]), [str(b) for b in _pb])
kontrol("AI'a giden metinde var", "Radyus: feature failed"
        in _ps.modele_metin(), _ps.modele_metin()[:600])
_ps = _pe.calistir("doc.addObject('Part::Box', 'Baska')", "ilgisiz adim")
kontrol("sonraki adimda YENI bulgu degil, tek satir", not any(
    b.tur == "feature failed" for b in _ps.dogrulama.bulgular) and any(
    "still failed" in o and "Radyus" in o for o in _ps.dogrulama.olcumler),
    _ps.dogrulama.olcumler)
App.closeDocument(_pd.Name)
App.setActiveDocument(_hd.Name)

bolum("parmak izi SIMETRIK degisikligi goruyor")
def _oluklu(w):
    return Part.makeBox(20, 20, 10, App.Vector(-10, -10, 0)).cut(
        Part.makeBox(w, 30, 10, App.Vector(-w / 2, -15, 6)))
kontrol("oluk iki yana esit genisleyince iz degisiyor",
        dg._parmak_izi(_oluklu(4)) != dg._parmak_izi(_oluklu(8)))
kontrol("ayni sekil ayni iz",
        dg._parmak_izi(_oluklu(4)) == dg._parmak_izi(_oluklu(4)))

bolum("AG KONTROLU — kusur ADIMINDA ve bir kez")
# Olculen: kanat derzinin acik kenari ve rakamlarin kendini kesmesi olustugu
# adimda gorulmedi; 15 blok sonra print_check'te cikti.
_ak = _hd.addObject("Part::Feature", "AgKati")
_ak.Shape = Part.makeBox(10, 10, 10, App.Vector(200, 0, 0))
_hd.recompute()
_r1 = dg.dogrula(_hd, ["AgKati"])
kontrol("temiz kati: 'mesh (0.1 mm) clean'",
        any("mesh (0.1 mm) clean" in o and "AgKati" in o for o in _r1.olcumler),
        _r1.olcumler)
kontrol("ag kontrolu KOSAN listesinde",
        any(k.startswith("mesh of solids") for k in _r1.kosan), _r1.kosan)
_ak.Shape = Part.makeCompound([Part.makeBox(10, 10, 10, App.Vector(200, 0, 0)),
                               Part.makeBox(10, 10, 10, App.Vector(205, 5, 5))])
_hd.recompute()
_r2 = dg.dogrula(_hd, ["AgKati"])
_ag_bulgu = [str(b) for b in _r2.bulgular if b.tur == "mesh defect"]
_yaz("       " + " | ".join(_ag_bulgu))
kontrol("kendini kesen ag BULGU", bool(_ag_bulgu)
        and "self-intersection" in _ag_bulgu[0], [str(b) for b in _r2.bulgular])
kontrol("'BU ADIMDA bozuldu' diyor (once temizdi)",
        bool(_ag_bulgu) and "BROKE IN THIS STEP" in _ag_bulgu[0], _ag_bulgu)
kontrol("ilk kesisme KONUMU yaziyor",
        bool(_ag_bulgu) and "first at (" in _ag_bulgu[0], _ag_bulgu)
_r3 = dg.dogrula(_hd, ["AgKati"])
kontrol("degismeyen kusur TEKRAR bulgu olmuyor",
        not any(b.tur == "mesh defect" for b in _r3.bulgular),
        [str(b) for b in _r3.bulgular])
kontrol("...ama sessiz de kalmiyor ('still')",
        any("still" in o and "AgKati" in o for o in _r3.olcumler), _r3.olcumler)
_ak.Shape = Part.makeBox(10, 10, 10, App.Vector(200, 0, 0))
_hd.recompute()
_r4 = dg.dogrula(_hd, ["AgKati"])
kontrol("duzelince 'mesh now clean'",
        any("mesh now clean" in o for o in _r4.olcumler), _r4.olcumler)

bolum("YUZ YUZE degen kutular olculmuyor (123 sn'lik distToShape)")
_ya = _hd.addObject("Part::Feature", "YuzA")
_ya.Shape = Part.makeBox(10, 10, 10, App.Vector(0, 300, 0))
_yb = _hd.addObject("Part::Feature", "YuzB")
_yb.Shape = Part.makeBox(10, 10, 10, App.Vector(10, 300, 0))
_yc = _hd.addObject("Part::Feature", "YuzC")
_yc.Shape = Part.makeBox(10, 10, 10, App.Vector(5, 300, 0))
_hd.recompute()
kontrol("yuz yuze kutular: yalniz temas",
        _olcum._kutular_yalniz_degiyor_mu(_ya, _yb))
kontrol("ust uste binen kutular: yalniz temas DEGIL",
        not _olcum._kutular_yalniz_degiyor_mu(_ya, _yc))
_hd.removeObject("YuzC")
_hd.recompute()
_r5 = dg.dogrula(_hd, ["YuzA"])
kontrol("tarama yuz yuze cifti SAYIYOR ve olcmuyor",
        any("face-to-face pairs not measured" in o for o in _r5.olcumler),
        _r5.olcumler)
kontrol("yuz yuze cift GECIS bulgusu degil",
        not any(b.tur == "intersects" for b in _r5.bulgular),
        [str(b) for b in _r5.bulgular])

bolum("tarama yolunda yalniz HACIM")
_va = Part.makeBox(10, 10, 10)
_vb = Part.makeBox(10, 10, 10, App.Vector(5, 0, 0))
_vc = Part.makeBox(10, 10, 10, App.Vector(50, 0, 0))
_oa = _hd.addObject("Part::Feature", "HacimA"); _oa.Shape = _va
_ob = _hd.addObject("Part::Feature", "HacimB"); _ob.Shape = _vb
_oc = _hd.addObject("Part::Feature", "HacimC"); _oc.Shape = _vc
_hd.recompute()
_d1 = _olcum._cift_olc(_oa, _ob, mesafe_olc=False)
kontrol("binen katilar: gecis + hacim",
        _d1["gecis"] and abs(_d1["hacim"] - 500) < 1e-3, _d1.get("satir"))
_d2 = _olcum._cift_olc(_oa, _oc, mesafe_olc=False)
kontrol("ayri katilar: 'not intersecting' (mesafe olculmedi)",
        _d2["hukum"] == "not intersecting" and not _d2["gecis"], _d2.get("satir"))
_d3 = _olcum._cift_olc(_oa, _oc)
kontrol("varsayilan yol mesafeyi hala olcuyor (check_overlap)",
        _d3["hukum"] == "apart" and abs(_d3["mesafe"] - 40) < 1e-6, _d3.get("satir"))
App.closeDocument(_hd.Name)

bolum("olculemeyen cift TEMIZ sayilmiyor (0.8.4)")
import Mesh
_md = App.newDocument("OlculemeyenTest")


def _kati(ad, x, boy=10):
    o = _md.addObject("Part::Feature", ad)
    o.Shape = Part.makeBox(boy, 10, 10, App.Vector(x, 0, 0))
    return o


def _ag(ad, x):
    o = _md.addObject("Mesh::Feature", ad)
    m = Mesh.createBox(10, 10, 10)
    m.translate(x, 5, 5)
    o.Mesh = m
    return o


_m1, _m2, _m3 = _ag("Ag1", 1005), _ag("Ag2", 1008), _ag("Ag3", 1100)
_md.recompute()
_r = _olcum.cakisma_kontrol(_m1, _m2, _m3, yaz=False)
kontrol("ic ice iki mesh bulunuyor (700 mm3)",
        len(_r["gecisler"]) == 1 and not _r["calismayan"]
        and abs(_r["gecisler"][0]["hacim"] - 700) < 7, _r["satir"])
_r = _olcum.cakisma_kontrol(_m1, _m2, yaz=False)
kontrol("ic ice iki mesh: uydurma mesafe yok",
        "INTERSECTS" in _r["satir"] and "mm apart" not in _r["satir"],
        _r["satir"])
_r = _olcum.cakisma_kontrol(_m1, _m3, yaz=False)
kontrol("ayri iki mesh: gecmiyor, mesafe var",
        "does NOT pass through" in _r["satir"] and "mm apart" in _r["satir"],
        _r["satir"])
import MeshPart
_V3 = App.Vector
_buyuk = Part.makeBox(40, 40, 20)
_delikli = _buyuk.cut(Part.makeCylinder(10, 20, _V3(20, 20, 0)))
for _ad, _s1, _s2, _bek in (
        ("tam gomulu", _buyuk, Part.makeBox(5, 5, 5, _V3(10, 10, 10)), 1),
        ("capraz cubuk", Part.makeBox(100, 10, 10),
         Part.makeBox(10, 100, 10, _V3(45, -45, 0)), 1),
        ("1 mm batan sivri uc", _buyuk,
         Part.makeCone(3, 0, 5, _V3(20, 20, 24), _V3(0, 0, -1)), 1),
        ("0.5 mm siki mil", _delikli,
         Part.makeCylinder(10.5, 20, _V3(20, 20, 0)), 1),
        ("ayni capta mil ve delik", _delikli,
         Part.makeCylinder(10, 20, _V3(20, 20, 0)), 0),
        ("ustune konan kutu", _buyuk,
         Part.makeBox(5, 5, 5, _V3(5, 5, 20)), 0),
        ("ic boslukta duran top", _buyuk.cut(
            Part.makeBox(30, 30, 16, _V3(5, 5, 2))),
         Part.makeSphere(6, _V3(20, 20, 10)), 0)):
    for _tur in ("mesh", "kati"):
        _x = _md.addObject("Mesh::Feature", "Bir")
        _x.Mesh = MeshPart.meshFromShape(Shape=_s1, LinearDeflection=0.1)
        _y = _md.addObject("Mesh::Feature" if _tur == "mesh"
                           else "Part::Feature", "Iki")
        if _tur == "mesh":
            _y.Mesh = MeshPart.meshFromShape(Shape=_s2, LinearDeflection=0.1)
        else:
            _y.Shape = _s2
        _d = _olcum._cift_olc(_x, _y)
        _g = _s1.common(_s2).Volume
        kontrol("mesh x %s, %s: %s" % (_tur, _ad, "geciyor" if _bek else
                                       "gecmiyor"),
                bool(_d["gecis"]) == bool(_bek) and not _d.get("calismadi")
                and (not _bek or abs(_d["hacim"] - _g) < 0.12 * _g),
                (_g, _d["satir"]))
        _md.removeObject(_x.Name)
        _md.removeObject(_y.Name)
_k = _md.addObject("Part::Feature", "Asil")
_k.Shape = Part.makeCylinder(8, 20, _V3(0, 300, 0))
_x = _md.addObject("Mesh::Feature", "AsilinSTLi")
_x.Mesh = MeshPart.meshFromShape(Shape=_k.Shape, LinearDeflection=0.1)
_rap = dg.dogrula(_md, ["Asil", "AsilinSTLi"])
kontrol("parcanin kendi STL kopyasi yanlis alarm degil",
        not any(b.tur == "intersects" for b in _rap.bulgular)
        and any("mesh copy" in x for x in _rap.olcumler),
        [str(b) for b in _rap.bulgular] + _rap.olcumler)
_rap = dg.dogrula(_md, ["Ag1"])
kontrol("otomatik tarama mesh komsuyu BULUYOR",
        [b.tur for b in _rap.bulgular].count("intersects") == 1,
        [str(b) for b in _rap.bulgular])
_rap = dg.dogrula(_md, ["Ag3"])
kontrol("uzaktaki mesh icin bulgu yok",
        not any(b.tur == "intersects" for b in _rap.bulgular), _rap.atlanan)
_acik = _md.addObject("Mesh::Feature", "AcikAg")
_acik.Mesh = Mesh.Mesh([f.Points for f in _m1.Mesh.Facets[:-1]])
_r = _olcum.cakisma_kontrol(_acik, _m2, yaz=False)
kontrol("acik mesh: NOT RUN ve sebebi",
        "NOT RUN" in _r["satir"] and "open mesh" in _r["satir"], _r["satir"])
_md.removeObject("AcikAg")


class _PatlayanSekil:
    """common() patlayan bir kati (OCC'nin bozuk STEP'te yaptigi)."""

    def __init__(self, s):
        self._s = s

    def __getattr__(self, ad):
        return getattr(self._s, ad)

    def common(self, _):
        raise RuntimeError("BOPAlgo hata")


_k1, _k2, _k3 = _kati("K1", 0), _kati("K2", 5), _kati("K3", 500)
_md.recompute()
_asil_sekil = _olcum._dunya_sekli
_olcum._dunya_sekli = lambda o: (_PatlayanSekil(_asil_sekil(o))
                                 if o.Name in ("K1", "K2") else _asil_sekil(o))
try:
    _r = _olcum.cakisma_kontrol(_k1, _k2, yaz=False)
    kontrol("patlayan common: 'does NOT pass through' DEMIYOR",
            "NOT RUN" in _r["satir"] and "does NOT" not in _r["satir"]
            and _r["calismayan"], _r["satir"])
    _r = _olcum.cakisma_kontrol(_k1, _k2, _k3, yaz=False)
    kontrol("patlayan common: toplu rapor da temiz demiyor",
            "NO INTERSECTING" not in _r["satir"] and "NOT RUN" in _r["satir"],
            _r["satir"])
    _rap = dg.dogrula(_md, ["K1"])
    kontrol("patlayan common: otomatik tarama soyluyor",
            any("could not intersect" in " ".join(str(x).split())
                for x in _rap.atlanan), _rap.atlanan)
finally:
    _olcum._dunya_sekli = _asil_sekil

bolum("mesafe yalniz iki nesne sorulunca olculuyor (hiz)")
_sayac = []
_asil_cift = _olcum._cift_olc
_olcum._cift_olc = lambda *a, **k: (_sayac.append(k.get("mesafe_olc")),
                                    _asil_cift(*a, **k))[1]
try:
    _r3 = _olcum.cakisma_kontrol(_k1, _k2, _k3, yaz=False)
    _r2 = _olcum.cakisma_kontrol(_k1, _k3, yaz=False)
finally:
    _olcum._cift_olc = _asil_cift
kontrol("uc nesnede mesafe istenmiyor, ikide isteniyor",
        _sayac == [False, True], _sayac)
kontrol("uzak iki nesnenin araligi hala yaziliyor",
        "490.0 mm apart" in _r2["satir"] or "490 mm apart" in _r2["satir"],
        _r2["satir"])
kontrol("kesisen cift hacmiyle bulunuyor", len(_r3["gecisler"]) == 1
        and abs(_r3["gecisler"][0]["hacim"] - 500) < 1e-3, _r3["satir"])

bolum("measure: dik parcaya TILTED demiyor")


def _olcu(sekil):
    o = _md.addObject("Part::Feature", "Olculen")
    o.Shape = sekil
    return _olcum.olc(o, yaz=False)


_sil = Part.makeCylinder(10, 30)
_L = Part.makeBox(60, 5, 20).fuse(Part.makeBox(5, 40, 20)).removeSplitter()
for _ad, _s in (("silindir", _sil), ("koni", Part.makeCone(10, 4, 30)),
                ("kure", Part.makeSphere(8)), ("kutu", Part.makeBox(5, 20, 60)),
                ("dik L profil", _L), ("simit", Part.makeTorus(20, 4))):
    _d = _olcu(_s)
    kontrol("dik %s: TILTED yok" % _ad, not _d.get("yatik"), _d.get("satir"))
_s = _sil.copy()
_s.rotate(App.Vector(), App.Vector(1, 0, 0), 30)
_d = _olcu(_s)
kontrol("30 derece yatik silindir: TILTED ve gercek olcu 30x20x20",
        _d.get("yatik") and all(abs(x - y) < 0.01 for x, y in zip(
            sorted(_d["kendi_boy"]), (20, 20, 30))), _d.get("satir"))
_s = Part.makeBox(5, 20, 60)
_s.rotate(App.Vector(), App.Vector(1, 1, 0), 25)
_d = _olcu(_s)
kontrol("yatik kutu hala TILTED",
        _d.get("yatik") and all(abs(x - y) < 0.01 for x, y in zip(
            sorted(_d["kendi_boy"]), (5, 20, 60))), _d.get("satir"))
App.closeDocument(_md.Name)

_yaz("")
_yaz("=" * 70)
_yaz("GECTI %d   BASARISIZ %d" % (gecti, basarisiz))
_yaz("=" * 70)
