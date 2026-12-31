"""Values written past a spreadsheet's cells.

`doc.Dimensions.wall = 25` looks right: the model follows, no error. But only
the shown value changes, the CELL keeps the old one, and after closing and
opening the file the part is back at the old size (measured, FreeCAD 1.1.3).
"""

from __future__ import annotations

import re

import FreeCAD as App

_HUCRE = re.compile(r"^[A-Z]{1,2}[0-9]+$")


def _ayni_mi(icerik: str, deger):
    """Is `deger` what the cell says? None: the cell holds a formula."""
    icerik = icerik.strip()
    if isinstance(deger, str):
        if icerik.startswith("="):
            return None
        return icerik.lstrip("'") == deger
    try:
        hucre = App.Units.Quantity(icerik.lstrip("="))
        simdi = App.Units.Quantity(str(deger))
    except Exception:                                            # noqa: BLE001
        return None
    if hucre.Unit != simdi.Unit:
        return False
    return abs(hucre.Value - simdi.Value) <= 1e-9 * max(1.0, abs(hucre.Value))


def duzelt(doc, adlar) -> list[str]:
    """Moves such values into their cells. Returns one line per cell.

    Call it after a recompute: until then a cell written the right way has
    not reached its property yet. A formula is not overwritten; there the
    written value is dropped, and the line says so.
    """
    satirlar, formuller, yazildi = [], [], False
    for ad in sorted(adlar):
        t = doc.getObject(ad)
        if getattr(t, "TypeId", "") != "Spreadsheet::Sheet":
            continue
        for oz in t.PropertiesList:
            hucre = t.getCellFromAlias(oz) or (oz if _HUCRE.match(oz) else None)
            if not hucre:
                continue
            icerik = t.getContents(hucre)
            if not icerik:
                continue
            deger = getattr(t, oz)
            ayni = _ayni_mi(icerik, deger)
            if ayni is None:
                formuller.append((t, oz, hucre, icerik, deger))
            elif not ayni:
                t.set(hucre, str(deger))
                yazildi = True
                satirlar.append(
                    f"{t.Name}.{oz} = {deger} changes only the shown value "
                    f"and is lost when the file is opened again; the cell was "
                    f"set for you. Write {t.Name}.set('{hucre}', "
                    f"'{deger}') yourself")
    if yazildi:
        doc.recompute()
        return satirlar            # formulas have just moved with it
    for t, oz, hucre, icerik, deger in formuller:
        t.recomputeCells(hucre)
        if str(getattr(t, oz)) != str(deger):
            t.touch()
            yazildi = True
            satirlar.append(
                f"{t.Name}.{oz} = {deger} was dropped: cell {hucre} holds the "
                f"formula {icerik}. Change what the formula reads, or replace "
                f"it with {t.Name}.set('{hucre}', '{deger}')")
    if yazildi:
        doc.recompute()
    return satirlar
