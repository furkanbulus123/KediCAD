"""Turns the open document into text.

A rule followed from the start: **the selection section is the most valuable
byte.** "Make this face 3 mm deeper" only works when the selected sub-element
name (Face7), the feature that produced it AND what that face is (plane or
cylinder, which way it faces, what radius) are all known.

MEASURED: this was the most frequently repeated loss. The user picks a face
in 3D and says "this one"; only `sub=Face7` reached the model. The model did
NOT KNOW whether Face7 was a plane or a cylinder, where it faced or what its
diameter was, and guessed. A wrong guess cost another turn.

BUDGET BEHAVIOUR. The old version cut the text from the end; at the limit
that trimmed the tail of the object list first and then, if needed, the
selection — i.e. it threw away the most valuable bytes first. New
behaviour: the header and the selection are NEVER trimmed; trimming only
happens in the object list and follows relevance (selected objects >
neighbours of the selection > the rest). A cheap version of ordering by
graph distance.
"""

from __future__ import annotations

import math
import re

import FreeCAD as App

from ..kutu import gercek_kutu

BUTCE = 12_000  # characters

# Short type names used in sub-element summaries. Part's class names
# ('Plane', 'Cylinder', ...) are already short and clear; only the long
# ones are abbreviated.
_TIP_KISA = {
    "BSplineSurface": "bspline",
    "SurfaceOfRevolution": "revolution",
    "SurfaceOfExtrusion": "extrusion",
    "BSplineCurve": "bspline",
    "ArcOfCircle": "arc",
    "ArcOfEllipse": "arc_ellipse",
}


def _sayi(x) -> str:
    try:
        v = float(x)
        # Turn -0.0 into zero: OCC produces it a lot on axes and
        # 'axis=(-0,-0,-1)' is both ugly and makes the reader pause over
        # "what does minus zero mean".
        # Round-off noise is zero too. Measured (heykel log, 2026-12-16):
        # every Tower feature line read `@(132,-17,-5.59552e-14)` and a
        # sketch `14x3.55271e-15x9 mm`. A millionth of a millimetre is no
        # dimension; it only costs bytes and makes the model pause.
        if v == 0 or abs(v) < 1e-6:
            v = 0.0
        return f"{v:.6g}"
    except Exception:
        return str(x)


def _vek(v) -> str:
    try:
        return f"({_sayi(v.x)},{_sayi(v.y)},{_sayi(v.z)})"
    except Exception:
        return ""


def _kutu(o) -> str:
    b = None
    try:
        b = gercek_kutu(o.Shape)
    except Exception:
        # Mesh::Feature has NO Shape. In the old version this except quietly
        # returned empty, so the model NEVER saw a mesh's dimensions. The
        # log has the model's own sentence: "the diameter of the mesh object
        # is not in the context" — and so it created a measurement object in
        # the document just to learn one number.
        try:
            b = o.Mesh.BoundBox
        except Exception:
            return ""
    try:
        # For an EMPTY shape OCC gives "-inf x -inf" and 1.8e308 corners.
        # Writing that into the context is both noise and misleading: the
        # model thinks it saw a dimension. Empty shapes are already reported
        # as findings by verification.
        if not all(math.isfinite(v) for v in
                   (b.XLength, b.YLength, b.ZLength, b.XMin, b.YMin, b.ZMin)):
            return ""
        return (f"{_sayi(b.XLength)}x{_sayi(b.YLength)}x{_sayi(b.ZLength)} mm"
                f" @({_sayi(b.XMin)},{_sayi(b.YMin)},{_sayi(b.ZMin)})")
    except Exception:
        return ""


def _mesh_ozeti(o) -> str:
    """One-line status for a mesh object. Empty if it is not a mesh.

    Why these: facet count answers "how big", closed/components answers
    "is it printable". All three are free (measured: 0.01 s total at 12850
    facets) and they are what the model asks about most.
    """
    try:
        m = o.Mesh
        facet = int(m.CountFacets)
    except Exception:
        return ""
    p = [f"mesh facet={facet}"]
    try:
        p.append("closed" if m.isSolid() else "OPEN(has holes)")
    except Exception:
        pass
    try:
        n = int(m.countComponents())
        if n != 1:
            p.append(f"components={n}")
    except Exception:
        pass
    return " ".join(p)


def _tip_adi(nesne) -> str:
    ad = type(nesne).__name__
    return _TIP_KISA.get(ad, ad.lower())


def _alt_eleman(o, ad: str):
    """'Face7' -> Part.Face. None if not found; NEVER raises."""
    try:
        return o.Shape.getElement(ad)
    except Exception:
        pass
    try:
        return getattr(o.Shape, ad)
    except Exception:
        return None


def _alt_eleman_ozeti(o, ad: str) -> str:
    """GEOMETRIC summary of the selected face/edge — one short line.

    Example output:
        plane area=1200 normal=(0,0,1)
        cylinder r=4 axis=(0,0,1) area=75.4
        line len=20
        circle r=3 center=(10,0,5)
    """
    e = _alt_eleman(o, ad)
    if e is None:
        return ""

    p: list[str] = []

    yuzey = getattr(e, "Surface", None)
    egri = getattr(e, "Curve", None)

    if yuzey is not None:                       # --- face ---
        p.append(_tip_adi(yuzey))
        # Radius: direct on cylinder/sphere/torus; a cone has two radii.
        for alan, etiket in (("Radius", "r"), ("Radius1", "r1"),
                             ("Radius2", "r2")):
            d = getattr(yuzey, alan, None)
            if d is not None:
                p.append(f"{etiket}={_sayi(d)}")
        eksen = getattr(yuzey, "Axis", None)
        if eksen is not None:
            # On a plane, Axis is the normal itself; on curved surfaces the rotation axis.
            p.append(("normal=" if _tip_adi(yuzey) == "plane" else "axis=")
                     + _vek(eksen))
        merkez = getattr(yuzey, "Center", None)
        if merkez is not None:
            p.append("center=" + _vek(merkez))
        try:
            p.append(f"area={_sayi(e.Area)}")
        except Exception:
            pass

    elif egri is not None:                      # --- edge ---
        p.append(_tip_adi(egri))
        d = getattr(egri, "Radius", None)
        if d is not None:
            p.append(f"r={_sayi(d)}")
        merkez = getattr(egri, "Center", None)
        if merkez is not None:
            p.append("center=" + _vek(merkez))
        try:
            p.append(f"len={_sayi(e.Length)}")
        except Exception:
            pass

    else:                                       # --- vertex ---
        nokta = getattr(e, "Point", None)
        if nokta is not None:
            p.append("vertex=" + _vek(nokta))

    return " ".join(x for x in p if x)


def _yerlesim(o) -> str:
    """Write a non-identity Placement. Stay silent if identity — do not waste bytes."""
    try:
        yer = o.Placement
        taban, donme = yer.Base, yer.Rotation
        bos_taban = taban.Length < 1e-9
        bos_donme = abs(donme.Angle) < 1e-9
        if bos_taban and bos_donme:
            return ""
        parca = []
        if not bos_taban:
            parca.append("pos=" + _vek(taban))
        if not bos_donme:
            parca.append(f"rot={_sayi(donme.Angle * 180.0 / 3.141592653589793)}"
                         f"deg@{_vek(donme.Axis)}")
        return " ".join(parca)
    except Exception:
        return ""


def _secim() -> tuple[list[str], set[str]]:
    """Selected objects + sub-elements + the feature that made them + geometry.

    Returns: (lines, selected object names). The names are needed to set
    priority when trimming to budget.
    """
    satir: list[str] = []
    adlar: set[str] = set()
    try:
        import FreeCADGui as Gui
        secimler = Gui.Selection.getSelectionEx()
    except Exception:
        return satir, adlar

    for s in secimler:
        o = s.Object
        adlar.add(o.Name)
        temel = f"  {o.Name} ({o.TypeId}) label={o.Label!r}"

        # The selected object's own size and position — to see what grows
        # when told "make this 3 mm bigger".
        ek = []
        k = _kutu(o)
        if k:
            ek.append("bbox=" + k)
        m = _mesh_ozeti(o)
        if m:
            ek.append(m)
        y = _yerlesim(o)
        if y:
            ek.append(y)
        nesne_satiri = temel + (("  " + " ".join(ek)) if ek else "")

        alt = list(s.SubElementNames or ())
        if not alt:
            satir.append(nesne_satiri)
            continue

        satir.append(nesne_satiri)
        for ad in alt:
            iz = ""
            try:
                # WHICH feature produced this face/edge — the answer to "change that"
                gecmis = o.getElementHistory(ad)
                if gecmis:
                    iz = (f"  <- {gecmis[0][0].Name}"
                          if hasattr(gecmis[0][0], "Name") else "")
            except Exception:
                pass
            nokta = ""
            try:
                p = s.PickedPoints[alt.index(ad)]
                nokta = f" picked={_vek(p)}"
            except Exception:
                pass
            ozet = _alt_eleman_ozeti(o, ad)
            satir.append(f"    sub={ad}"
                         + (f" {ozet}" if ozet else "")
                         + nokta + iz)
    return satir, adlar


# "@Pad" or "@Pad.Face3" in the user's message (the panel's "@ Selection"
# button writes them; typing one by hand works too).
_ISARET = re.compile(r"(?<!\w)@(\w+)(?:\.((?:Face|Edge|Vertex)\d+))?")
AZAMI_ISARET = 30


def secim_isaretleri() -> list[str]:
    """The current selection as tokens: ["@Pad.Face3", "@Box"]."""
    try:
        import FreeCADGui as Gui
        secimler = Gui.Selection.getSelectionEx()
    except Exception:
        return []
    isaret: list[str] = []
    for s in secimler:
        alt = [a.split(".")[-1] for a in (s.SubElementNames or ()) if a]
        isaret += [f"@{s.Object.Name}.{a}" for a in alt] or [f"@{s.Object.Name}"]
    return list(dict.fromkeys(isaret))


def isaret_metni(metin: str, doc=None) -> str:
    """Describes the @tokens in a message as a <references> block.

    The selection is sent anyway, but it cannot say WHICH face is "this" and
    which is "that" in "make this parallel to that". Read at SEND time, so
    sizes are current. A word after @ that is not an object is left alone.
    """
    doc = doc or App.ActiveDocument
    if doc is None:
        return ""
    satir: list[str] = []
    for ad, alt in dict.fromkeys(_ISARET.findall(metin or "")):
        o = doc.getObject(ad)
        if o is None:
            continue
        if alt:
            ozet = _alt_eleman_ozeti(o, alt) or "NOT FOUND, the model changed"
            satir.append(f"  @{ad}.{alt}: {ozet}")
        else:
            k = _kutu(o)
            satir.append(f"  @{ad}: {o.TypeId} label={o.Label!r}"
                         + (f" bbox={k}" if k else ""))
        if len(satir) >= AZAMI_ISARET:
            break
    if not satir:
        return ""
    return "\n".join(["<references>"] + satir + ["</references>"])


def _komsular(doc, secili: set[str]) -> set[str]:
    """One hop beyond the selection: its inputs and whatever uses it."""
    yakin: set[str] = set()
    for ad in secili:
        o = doc.getObject(ad)
        if o is None:
            continue
        for liste in ("OutList", "InList"):
            try:
                for x in getattr(o, liste, ()) or ():
                    yakin.add(x.Name)
            except Exception:
                pass
    return yakin - secili


def _kirpma_notu(n: int) -> str:
    return (f"  … {n} entries trimmed for budget "
            f"(selection and its neighbours kept)")


# Room the note line takes in the budget. The number of digits is not known
# in advance, so the widest case is measured.
_NOT_PAYI = len(_kirpma_notu(999_999)) + 1


def _nesne_satiri(o) -> str:
    girdi = [f"  {o.Name} ({o.TypeId})"]
    if o.Label and o.Label != o.Name:
        girdi.append(f"label={o.Label!r}")
    k = _kutu(o)
    if k:
        girdi.append(k)
    m = _mesh_ozeti(o)
    if m:
        girdi.append(m)
    try:
        bagli = [x.Name for x in o.OutList if not _orijin_iskeleti_mi(x)]
        if bagli:
            girdi.append("<- " + ",".join(bagli[:4])
                         + (f",… ({len(bagli)} inputs)" if len(bagli) > 4 else ""))
    except Exception:
        pass
    o_metni = _orijin_metni(o)
    if o_metni:
        girdi.append(o_metni)
    return " ".join(girdi)


# --- bodies and origins ------------------------------------------------------
#
# WHY A BODY IS ONE ENTRY. Measured on the heykel log (2026-12-16): 80% of
# every message before the auto-compaction was this object list (357K of
# 448K characters). In the last list 84 lines were PartDesign features and
# EVERY ONE of them carried the same thing — the bbox of the whole body up to
# that feature (`ArmsCrown ... 36x33x52`, `ArmsBorder ... 36x33x52`, ...).
# 36 more lines were origin axes and planes. And the budget trim, which
# drops the oldest entries first, had dropped the BODY lines themselves: the
# model saw 84 copies of a stale box and not the body's real size.
#
# So a body is now one entry: its real box, tip and origin planes on one
# line, then its features IN ORDER with their type and their inputs (the
# sketch of a Pad, the feature a sketch is attached to). Nothing the model
# used is dropped: the names, types, order and links are all still there;
# only the repeated box goes. A sketch keeps its own box — that one IS its
# own geometry, not the body's.

_ORIJIN_PARCALARI = ("App::Line", "App::Plane", "App::Point")


def _orijin_iskeleti_mi(o) -> bool:
    """An App::Origin or one of its axes/planes/point (auto-created scaffolding).

    A user's own App::Plane that is NOT inside an origin is real work and
    stays in the list.
    """
    tip = getattr(o, "TypeId", "") or ""
    if tip == "App::Origin":
        return True
    if tip in _ORIJIN_PARCALARI:
        try:
            return any(getattr(x, "TypeId", "") == "App::Origin"
                       for x in o.InList)
        except Exception:
            return False
    return False


def _orijin_metni(kap) -> str:
    """'origin=Origin003[X_Axis001,...,YZ_Plane001]' for a Body / App::Part.

    The axis and plane NAMES are what code needs to attach a sketch or a
    revolution axis; they differ per body (XY_Plane, XY_Plane001, ...), so
    they are written instead of being left to guesswork.
    """
    try:
        org = getattr(kap, "Origin", None)
        if org is None or getattr(org, "TypeId", "") != "App::Origin":
            return ""
        adlar = [f.Name for f in org.OriginFeatures
                 if getattr(f, "TypeId", "") in ("App::Line", "App::Plane")]
    except Exception:
        return ""
    return f"origin={org.Name}[{','.join(adlar)}]" if adlar else f"origin={org.Name}"


def _govdesi(o):
    """The PartDesign::Body this object is a feature of, or None."""
    try:
        ust = o.getParentGeoFeatureGroup()
        if ust is not None and ust.TypeId == "PartDesign::Body" and ust is not o:
            return ust
    except Exception:
        pass
    return None


def _ozellik_kisa(o) -> str:
    """One feature as a short token: Name:Type'Label'(inputs) [box] INVALID."""
    tip = (getattr(o, "TypeId", "") or "?").split("::")[-1]
    if tip == "SketchObject":
        tip = "Sketch"
    s = f"{o.Name}:{tip}"
    if o.Label and o.Label != o.Name:
        s += f"{o.Label!r}"
    # Inputs other than the chain predecessor (the order already says that)
    # and origin scaffolding: the sketch of a Pad, the support of a sketch,
    # the originals of a pattern, the base of a chamfer.
    try:
        taban = getattr(o, "BaseFeature", None)
        girdi = [x.Name for x in o.OutList
                 if x is not taban and not _orijin_iskeleti_mi(x)]
        if girdi:
            s += "(" + ",".join(girdi[:4]) + ("…" if len(girdi) > 4 else "") + ")"
    except Exception:
        pass
    if tip == "Sketch":
        k = _kutu(o)
        if k:
            s += f"[{k}]"
    try:
        durum = list(getattr(o, "State", []) or [])
        if "Invalid" in durum or "Error" in durum:
            s += " INVALID"
    except Exception:
        pass
    return s


def _satirla(ogeler: list[str], girinti: str, genislik: int = 110) -> list[str]:
    """Comma-joined tokens wrapped into lines (readable in the log too)."""
    satirlar, simdiki = [], ""
    for i, oge in enumerate(ogeler):
        parca = oge + ("," if i < len(ogeler) - 1 else "")
        if simdiki and len(simdiki) + 1 + len(parca) > genislik:
            satirlar.append(girinti + simdiki)
            simdiki = parca
        else:
            simdiki = (simdiki + " " + parca) if simdiki else parca
    if simdiki:
        satirlar.append(girinti + simdiki)
    return satirlar


def _govde_metni(govde, ozellikler: list, kisa: int = 0) -> str:
    """A body's entry. `kisa` > 0 lists only the last `kisa` features (budget)."""
    bas = [f"  {govde.Name} (PartDesign::Body)"]
    if govde.Label and govde.Label != govde.Name:
        bas.append(f"label={govde.Label!r}")
    k = _kutu(govde)
    if k:
        bas.append(k)
    try:
        if govde.Tip is not None:
            bas.append(f"tip={govde.Tip.Name}")
    except Exception:
        pass
    try:
        if getattr(govde, "BaseFeature", None) is not None:
            bas.append(f"base={govde.BaseFeature.Name}")
    except Exception:
        pass
    o_metni = _orijin_metni(govde)
    if o_metni:
        bas.append(o_metni)
    satirlar = [" ".join(bas)]
    if ozellikler:
        tokenler = [_ozellik_kisa(o) for o in ozellikler]
        if kisa and len(tokenler) > kisa:
            atlanan = len(tokenler) - kisa
            baslik = (f"    {len(tokenler)} features, last {kisa} in order "
                      f"({atlanan} earlier ones not listed for budget):")
            tokenler = tokenler[-kisa:]
        else:
            baslik = f"    {len(tokenler)} features in order:"
        satirlar.append(baslik)
        satirlar.extend(_satirla(tokenler, "      "))
    return "\n".join(satirlar)


class _Kayit:
    """One entry of the object list: a standalone object or a whole body."""

    __slots__ = ("anahtar", "oncelik", "sira", "metin", "govde", "ozellikler")

    def __init__(self, anahtar, oncelik, sira, metin, govde=None, ozellikler=None):
        self.anahtar = anahtar
        self.oncelik = oncelik
        self.sira = sira
        self.metin = metin
        self.govde = govde
        self.ozellikler = ozellikler or []


# How many features a body keeps when its list must be shortened for budget.
KISA_OZELLIK = 10


def _kayitlar(doc, sirali, secili: set[str], yakin: set[str]) -> list[_Kayit]:
    def oncelik(ad: str) -> int:
        return 0 if ad in secili else (1 if ad in yakin else 2)

    govdeler: dict[str, dict] = {}
    duz: list[_Kayit] = []
    for i, o in enumerate(sirali):
        # Origin scaffolding is named on its container's line. A SELECTED
        # origin plane still gets its own line: the user pointed at it.
        if _orijin_iskeleti_mi(o) and o.Name not in secili:
            continue
        g = o if getattr(o, "TypeId", "") == "PartDesign::Body" else _govdesi(o)
        if g is None:
            duz.append(_Kayit(o.Name, oncelik(o.Name), i, _nesne_satiri(o)))
            continue
        kayit = govdeler.setdefault(g.Name, {"govde": g, "sira": i,
                                              "oncelik": oncelik(g.Name)})
        # The entry sits where its NEWEST member is: a body being worked on
        # counts as new, and the trim drops the oldest first.
        kayit["sira"] = max(kayit["sira"], i)
        kayit["oncelik"] = min(kayit["oncelik"], oncelik(o.Name))

    for ad, k in govdeler.items():
        g = k["govde"]
        try:
            ozellikler = [x for x in (g.Group or []) if not _orijin_iskeleti_mi(x)]
        except Exception:
            ozellikler = []
        duz.append(_Kayit(ad, k["oncelik"], k["sira"],
                          _govde_metni(g, ozellikler), g, ozellikler))
    duz.sort(key=lambda k: k.sira)
    return duz


class NesneHafizasi:
    """What the model has already been shown of the object list in THIS chat.

    WHY. The whole list went out on every turn. With the bodies collapsed it
    is much shorter, but a step that touches one body still re-sent every
    other body unchanged. Those copies are already in the model's context,
    word for word; sending them again adds nothing it does not have.

    So after a full list, a turn sends only the entries that CHANGED, names
    what was removed and lists by name what is unchanged. It is lossless only
    while the earlier list is really in the model's context, so a FULL list
    goes out again:
      * on the first turn and every TAM_ARALIK turns (a recent complete copy
        near the end of the context),
      * after the chat was compacted (the earlier list was summarised away),
      * after a turn failed or was cancelled (it may never have arrived),
      * when another document is open, or when the change list would not be
        clearly shorter than the full one.
    """

    TAM_ARALIK = 8

    def __init__(self) -> None:
        self.sifirla()

    def sifirla(self) -> None:
        self.gorulen: dict[str, str] | None = None
        self.belge: str | None = None
        self.tur = 0


def belge_metni(doc=None, butce: int = BUTCE, hafiza: NesneHafizasi | None = None) -> str:
    doc = doc or App.ActiveDocument
    if doc is None:
        return "<document>No document is open.</document>"

    bas: list[str] = ["<document>"]
    basi = f"name={doc.Name} label={doc.Label!r} objects={len(doc.Objects)}"
    # App.Document has NO 'Modified' (tried on 1.1, AttributeError).
    # isTouched() tells whether there are unsaved changes.
    try:
        basi += f" touched={bool(doc.isTouched())}"
    except Exception:
        pass
    bas.append(basi)
    if getattr(doc, "FileName", ""):
        bas.append(f"file={doc.FileName}")

    # TOP OF THE UNDO STACK. The model may ask for an undo, but it can only
    # undo its own work; asking without seeing what is on top would be
    # blind. The first three entries are enough and keep the line short.
    try:
        adlar = list(getattr(doc, "UndoNames", ()) or ())
        if adlar:
            bas.append("undo_stack=" + " | ".join(adlar[:3]))
    except Exception:
        pass

    # Active Body — in PartDesign it decides where new features go
    try:
        import FreeCADGui as Gui
        gorunum = Gui.ActiveDocument.ActiveView
        body = gorunum.getActiveObject("pdbody")
        if body is not None:
            bas.append(f"active_body={body.Name}")
    except Exception:
        pass

    sec, secili = _secim()
    bas.append("<selection>")
    bas.extend(sec if sec else ["  (nothing selected)"])
    bas.append("</selection>")

    # --- object list -----------------------------------------------------
    # TopologicalSortedObjects on an EMPTY document prints the warning
    # "cyclic dependency detected (no root object)" to the FreeCAD console —
    # harmless, but it would litter the Report view every turn. With fewer
    # than 2 objects sorting is meaningless anyway.
    sirali = doc.Objects
    if len(doc.Objects) > 1:
        try:
            sirali = doc.TopologicalSortedObjects
        except Exception:
            pass

    yakin = _komsular(doc, secili) if secili else set()
    kayit = _kayitlar(doc, sirali, secili, yakin)
    tum_anahtarlar = {k.anahtar for k in kayit}

    # Length is computed EXACTLY, not estimated: lines are joined with "\n",
    # so each line costs its own length + 1, except the closing line.
    sabit_uzunluk = (sum(len(x) + 1 for x in bas)
                     + len("<objects>") + 1
                     + len("</objects>") + 1
                     + len("</document>"))
    toplam = sabit_uzunluk + sum(len(k.metin) + 1 for k in kayit)

    # Trim, stage 1: a long body list is SHORTENED before anything is
    # dropped — oldest, least relevant body first. Its line, box, tip and
    # latest features stay; dropping the whole entry would lose the body.
    if toplam > butce:
        for k in sorted(kayit, key=lambda k: (-k.oncelik, k.sira)):
            if toplam <= butce:
                break
            if k.govde is None or k.oncelik == 0 or len(k.ozellikler) <= KISA_OZELLIK:
                continue
            yeni = _govde_metni(k.govde, k.ozellikler, kisa=KISA_OZELLIK)
            toplam -= len(k.metin) - len(yeni)
            k.metin = yeni

    # Trim, stage 2: lowest priority first, and within that group the OLDEST
    # entry. Start from the oldest because the end of the document is
    # usually where work is happening (the tip in PartDesign, the last
    # boolean in Part).
    dusen = 0
    for k in sorted(kayit, key=lambda k: (-k.oncelik, k.sira)):
        if toplam <= butce:
            break
        if k.oncelik == 0:
            break                      # a selected object is NEVER dropped
        if dusen == 0:
            # The trim note ITSELF eats budget too. The first measurement
            # forgot it and produced 1232 characters where 1200 was asked.
            toplam += _NOT_PAYI
        toplam -= len(k.metin) + 1
        k.metin = None
        dusen += 1
    kalan = [k for k in kayit if k.metin is not None]

    def _paketle(nesne_satirlari: list[str]) -> str:
        p = bas + ["<objects>"] + nesne_satirlari
        if dusen:
            p.append(_kirpma_notu(dusen))
        p.append("</objects>")
        p.append("</document>")
        return "\n".join(p)

    metin = _paketle([k.metin for k in kalan])
    if len(metin) > butce:
        # Only reached if the SELECTION alone exceeds the budget — if it does
        # not fit even with the object list emptied. A crude cut, but the tag
        # is closed: a half-finished <document> confuses the model.
        kuyruk = "\n… (context trimmed)\n</document>"
        metin = metin[:max(0, butce - len(kuyruk))] + kuyruk

    if hafiza is None:
        return metin
    gonderilen = {k.anahtar: k.metin for k in kalan}

    def _tam() -> str:
        hafiza.gorulen = dict(gonderilen)
        hafiza.belge = doc.Name
        hafiza.tur = 0
        return metin

    if (hafiza.gorulen is None or hafiza.belge != doc.Name
            or hafiza.tur + 1 >= hafiza.TAM_ARALIK):
        return _tam()

    degisen = [k for k in kalan if hafiza.gorulen.get(k.anahtar) != k.metin]
    silinen = [a for a in hafiza.gorulen if a not in tum_anahtarlar]
    ayni = [k.anahtar for k in kalan if hafiza.gorulen.get(k.anahtar) == k.metin]

    satirlar = ["  (changes only: entries below changed or are new since an "
                "earlier turn; everything else is exactly as in the earlier list)"]
    satirlar += [k.metin for k in degisen]
    if silinen:
        satirlar.append("  removed: " + ", ".join(silinen))
    if ayni:
        adlar = ", ".join(ayni[:80]) + (" …" if len(ayni) > 80 else "")
        satirlar.append(f"  unchanged ({len(ayni)}): {adlar}")
    fark = _paketle(satirlar)

    # A change list that is not clearly shorter than the list itself only
    # makes the model piece things together for nothing.
    if len(fark) >= 0.6 * len(metin) or len(fark) > butce:
        return _tam()

    for k in degisen:
        hafiza.gorulen[k.anahtar] = k.metin
    for a in silinen:
        hafiza.gorulen.pop(a, None)
    hafiza.tur += 1
    return fark
