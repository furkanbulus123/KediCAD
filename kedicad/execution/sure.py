"""Time limit for the code the AI wrote.

WHY. The code runs on FreeCAD's GUI thread (the document is not thread-safe),
so an endless loop froze FreeCAD for good: no Cancel button can be pressed,
the only way out was killing FreeCAD and losing unsaved work.

HOW. A small watcher thread waits for the limit and then raises SureAsimi
INSIDE the running thread (PyThreadState_SetAsyncExc). The executor sees an
ordinary exception and rolls the transaction back, so a stopped run leaves
no half-finished model. signal.alarm is not used: it does not exist on
Windows.

WHAT IT CANNOT DO. The exception is delivered between two Python steps. One
single long FreeCAD/OCC call (a huge boolean) is not cut in the middle; the
run stops right after that call returns.

No Qt and no FreeCAD here: tested headless (tests/test_koruma_fc.py).
"""

from __future__ import annotations

import ctypes
import threading

_TEKRAR_SN = 0.25       # fire again if the code swallowed the exception


class SureAsimi(BaseException):
    """BaseException on purpose: `except Exception` in the code must not eat it."""

    sinir = 0.0

    def __str__(self) -> str:
        d = self.sinir
        sure = f"{d / 60:g} minutes" if d >= 60 else f"{d:g} seconds"
        return (f"stopped: the code ran longer than {sure} and FreeCAD was "
                "frozen. Everything it did was rolled back. Check for an "
                "endless loop, or split the work into smaller steps.")


def _gonder(tid: int, tur) -> None:
    ctypes.pythonapi.PyThreadState_SetAsyncExc(
        ctypes.c_ulong(tid), ctypes.py_object(tur) if tur else None)


class Sinir:
    """`with Sinir(300): exec(...)`. 0 or less means no limit."""

    def __init__(self, saniye: float) -> None:
        self._sn = float(saniye or 0)
        self._kilit = threading.Lock()
        self._olay = threading.Event()
        self._bitti = False
        self._tid = 0

    def __enter__(self) -> "Sinir":
        if self._sn > 0:
            SureAsimi.sinir = self._sn
            self._tid = threading.get_ident()
            threading.Thread(target=self._bekle, name="kedicad-limit",
                             daemon=True).start()
        return self

    def _bekle(self) -> None:
        bekleme = self._sn
        while not self._olay.wait(bekleme):
            with self._kilit:
                if self._bitti:
                    return
                _gonder(self._tid, SureAsimi)
            bekleme = _TEKRAR_SN

    def __exit__(self, *_hata) -> bool:
        if self._sn <= 0:
            return False
        # The exception can land on these very lines. Closing must still
        # finish, otherwise the watcher would keep firing into FreeCAD.
        while True:
            try:
                with self._kilit:
                    self._bitti = True
                    _gonder(self._tid, None)     # drop one not delivered yet
                self._olay.set()
                return False
            except SureAsimi:
                continue
