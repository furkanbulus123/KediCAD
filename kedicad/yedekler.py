"""Backups: where they go, how long they stay, how they come back.

One folder per document:  backups/<document>/<document>_<date>_<time>.FCStd

KEEPING RULE. The newest AZAMI_ADET copies of a document always stay,
however old. A copy beyond that is deleted only once it is also older than
AZAMI_GUN days. Two conditions because unsaved documents are all called
"Unnamed": on a busy day a count alone would throw out this morning's work.

No Qt here; the window is ui/yedek_penceresi.py.
"""

from __future__ import annotations

import datetime
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import config, log

AZAMI_ADET = 30
AZAMI_GUN = 30

_DAMGA = "%Y-%m-%d_%H%M%S"
# Only files with OUR name pattern are ever listed, moved or deleted.
_AD = re.compile(r"^(?P<belge>.+)_(?P<damga>\d{4}-\d\d-\d\d_\d{6})\.FCStd$")


@dataclass
class Yedek:
    belge: str
    zaman: datetime.datetime
    yol: Path

    @property
    def boyut(self) -> int:
        try:
            return self.yol.stat().st_size
        except OSError:
            return 0


def _coz(yol: Path) -> "Yedek | None":
    e = _AD.match(yol.name)
    if not e:
        return None
    try:
        zaman = datetime.datetime.strptime(e.group("damga"), _DAMGA)
    except ValueError:
        return None
    return Yedek(e.group("belge"), zaman, yol)


def yeni_yol(belge: str) -> Path:
    """Path for a new backup of this document (its folder is created)."""
    d = config.yedek_dizini() / belge
    d.mkdir(parents=True, exist_ok=True)
    an = datetime.datetime.now()
    # Two documents called "part" within one second: the second backup used to
    # overwrite the first.
    while (yol := d / f"{belge}_{an.strftime(_DAMGA)}.FCStd").exists():
        an += datetime.timedelta(seconds=1)
    return yol


def listele(belge: str = "", kok: "Path | None" = None) -> list:
    """Backups, NEWEST FIRST; of one document if `belge` is given."""
    kok = Path(kok) if kok else config.yedek_dizini()
    adaylar = list(kok.glob("*.FCStd")) + list(kok.glob("*/*.FCStd"))
    y = [x for x in map(_coz, adaylar) if x and (not belge or x.belge == belge)]
    return sorted(y, key=lambda x: x.zaman, reverse=True)


def duzenle(kok: "Path | None" = None,
            simdi: "datetime.datetime | None" = None) -> int:
    """Moves loose files (up to v0.4.1) into folders and applies the rule.

    Returns how many old copies were deleted. A file that cannot be moved or
    deleted (open elsewhere) is skipped; the next run tries again.
    """
    kok = Path(kok) if kok else config.yedek_dizini()
    simdi = simdi or datetime.datetime.now()
    for y in listele(kok=kok):
        if y.yol.parent == kok:
            hedef = kok / y.belge / y.yol.name
            try:
                hedef.parent.mkdir(exist_ok=True)
                if not hedef.exists():
                    shutil.move(str(y.yol), str(hedef))
            except OSError as e:
                log.uyari(f"backup not moved: {y.yol.name} ({e})")

    sayac: dict = {}
    silinen = 0
    for y in listele(kok=kok):
        sayac[y.belge] = sayac.get(y.belge, 0) + 1
        if sayac[y.belge] <= AZAMI_ADET:
            continue
        if (simdi - y.zaman).days < AZAMI_GUN:
            continue
        try:
            y.yol.unlink()
            silinen += 1
        except OSError as e:
            log.uyari(f"old backup not deleted: {y.yol.name} ({e})")
    if silinen:
        log.bilgi(f"{silinen} old backup(s) deleted")
    return silinen


def kopyala(yedek: Yedek, hedef) -> Path:
    """Copies a backup out. The backup itself is never opened: the next
    Ctrl+S would overwrite the only good copy."""
    hedef = Path(hedef)
    shutil.copy2(str(yedek.yol), str(hedef))
    return hedef
