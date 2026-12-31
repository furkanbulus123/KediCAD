"""Runs in its OWN FreeCAD (freecadcmd), started by arka_olcum.py.

Measures the pairs in the job file and writes one JSON line per pair. It gets
finished shapes, not the document: nothing is recomputed, no other addon is
loaded, and the user's file is never opened twice.
"""

import json
import os
import sys
import time


class _Parca:
    """What olcum._cift_olc needs to know about an object."""

    Document = None

    def __init__(self, ad):
        self.Name = ad


def calis(is_dosyasi):
    t0 = time.time()
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))
    import Part
    from kedicad.execution import olcum

    with open(is_dosyasi, encoding="utf-8") as f:
        is_ = json.load(f)
    hafiza = {}

    def parca(ad):
        o = _Parca(ad)
        anahtar = ("sekil", id(None), ad)
        if anahtar not in hafiza:
            s = Part.Shape()
            s.importBinary(is_["sekiller"][ad])
            hafiza[anahtar] = s
        return o

    with open(is_["sonuc"], "w", encoding="utf-8") as f:
        for a, b in is_["ciftler"]:
            if time.time() - t0 > is_["sure"]:
                break
            try:
                d = olcum._cift_olc(parca(a), parca(b), mesafe_olc=False,
                                    hafiza=hafiza)
            except Exception as e:                               # noqa: BLE001
                d = {"calismadi": True, "satir": f"{a} <-> {b}: "
                     f"NOT RUN ({type(e).__name__})"}
            f.write(json.dumps({
                "a": a, "b": b, "gecis": bool(d.get("gecis")),
                "calismadi": bool(d.get("calismadi")),
                "hacim": d.get("hacim", 0.0), "oran": d.get("oran", 0.0),
                "satir": d.get("satir", "")}) + "\n")
            f.flush()


if os.environ.get("KEDICAD_OLCUM_ISI"):
    try:
        calis(os.environ["KEDICAD_OLCUM_ISI"])
    finally:
        os._exit(0)               # no FreeCAD shutdown needed, and it is slow
