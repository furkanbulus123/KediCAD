"""The message box and the strip of attachments above it.

Everything that will be sent is visible in the strip first and can be removed
with its ×. That matters most for paths found in the message text: the user
may have pasted an error log that happens to name a file.
"""

from __future__ import annotations

import os

from PySide import QtCore, QtGui, QtWidgets

from .. import ekler

_KUCUK_RESIM = 28
_AD_GENISLIGI = 110


def _yerel_yollar(mime) -> list[str]:
    if not mime.hasUrls():
        return []
    return [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]


def _yalniz_resim(mime) -> bool:
    # Excel and Word put a PICTURE of the copied cells next to the text; the
    # user means the text.
    return mime.hasImage() and not (mime.hasFormat("text/plain")
                                    and mime.text().strip())


def birakilabilir(mime) -> bool:
    """Is there anything here we can attach. A dropped .FCStd is not ours:
    it is left to FreeCAD, which opens it."""
    yerel = _yerel_yollar(mime)
    if yerel:
        return any(ekler.destekli_mi(y) or os.path.isdir(y) for y in yerel)
    return _yalniz_resim(mime)


class MesajKutusu(QtWidgets.QPlainTextEdit):
    """Text box that hands pasted/dropped images and files to the strip."""

    def __init__(self, serit: "EkSeridi", parent=None) -> None:
        super().__init__(parent)
        self._serit = serit

    def canInsertFromMimeData(self, mime) -> bool:
        if _yerel_yollar(mime) or _yalniz_resim(mime):
            return birakilabilir(mime)
        return super().canInsertFromMimeData(mime)

    def insertFromMimeData(self, mime) -> None:
        if not self._serit.mime_al(mime):
            super().insertFromMimeData(mime)


class EkSeridi(QtWidgets.QScrollArea):
    """Holds the attachments of the message being written."""

    bildir = QtCore.Signal(str)              # a line for the chat

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.ekler: list[ekler.Ek] = []
        self._atilan: set[str] = set()       # the user removed it with ×
        self._bakilan: set[str] = set()      # typed path, could not be read
        self._klasor = ""                    # folder named in the message
        self._son_klasor = ""
        self._yapistirma = 0

        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored,
                           QtWidgets.QSizePolicy.Fixed)
        self._ic = QtWidgets.QWidget()
        self._sira = QtWidgets.QHBoxLayout(self._ic)
        self._sira.setContentsMargins(0, 0, 0, 0)
        self._sira.setSpacing(4)
        self._sira.addStretch(1)
        self.setWidget(self._ic)
        self.setVisible(False)

    def minimumSizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(0, self.height())     # never widens the panel

    # -- adding ------------------------------------------------------------

    def ekle(self, ek, sessiz: bool = False) -> bool:
        if ek.yol and any(e.yol and ekler.anahtar(e.yol) == ekler.anahtar(ek.yol)
                          for e in self.ekler):
            return True
        if len(self.ekler) >= ekler.AZAMI_ADET:
            if not sessiz:
                self.bildir.emit(f"{ek.ad} was not attached: at most "
                                 f"{ekler.AZAMI_ADET} attachments per message.")
            return False
        self.ekler.append(ek)
        self._ciz()
        return True

    def dosyalari_ekle(self, yollar) -> None:
        for yol in yollar:
            try:
                ek = ekler.dosyadan(yol)
            except ekler.EkHatasi as e:
                self.bildir.emit(f"Not attached — {e}")
                continue
            self._atilan.discard(ekler.anahtar(yol))
            if not self.ekle(ek):
                return

    def mime_al(self, mime) -> bool:
        """Takes files/an image from a paste or a drop. False: it is text."""
        yerel = _yerel_yollar(mime)
        if yerel:
            klasorler = [y for y in yerel if os.path.isdir(y)]
            self.dosyalari_ekle([y for y in yerel if y not in klasorler])
            if klasorler:
                # Not all of a folder at once: the user picks. After the drop
                # has finished, or the dialog would block the drag source.
                QtCore.QTimer.singleShot(
                    0, lambda: self.sec(klasorler[0]))
            return True
        if not _yalniz_resim(mime):
            return False
        resim = mime.imageData()
        if isinstance(resim, QtGui.QPixmap):
            resim = resim.toImage()
        self._yapistirma += 1
        try:
            self.ekle(ekler.goruntuden(resim, f"pasted-{self._yapistirma}.png"))
        except ekler.EkHatasi as e:
            self.bildir.emit(f"Not attached — {e}")
        return True

    def sec(self, klasor: str = "") -> None:
        """The file dialog, opened in `klasor` if given."""
        desen = " ".join("*" + u for u in ekler.RESIM + ekler.METIN)
        yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Attach images or text files",
            klasor or self._son_klasor, f"Images and text ({desen})")
        if yollar:
            self._son_klasor = os.path.dirname(yollar[0])
            self.dosyalari_ekle(yollar)

    # -- paths in the message text -----------------------------------------

    def metni_tara(self, metin: str, sessiz: bool = False) -> None:
        """Keeps the strip in step with the paths written in the message."""
        yazili = {ekler.anahtar(y): y for y in ekler.yollar(metin)}
        kalan = [e for e in self.ekler
                 if not e.yazilan or ekler.anahtar(e.yol) in yazili]
        degisti = len(kalan) != len(self.ekler)
        self.ekler = kalan
        self._atilan &= set(yazili)
        self._bakilan &= set(yazili)
        var = {ekler.anahtar(e.yol) for e in self.ekler if e.yol}
        for a, yol in yazili.items():
            if a in var or a in self._atilan or a in self._bakilan:
                continue
            try:
                ek = ekler.dosyadan(yol)
            except ekler.EkHatasi as e:
                # Remembered, not retried on every key press (an offline
                # network drive blocks for seconds).
                self._bakilan.add(a)
                if not sessiz and os.path.exists(yol):
                    self.bildir.emit(f"Not attached — {e}")
                continue
            ek.yazilan = True
            if not self.ekle(ek, sessiz):
                self._bakilan.add(a)
        klasor = ekler.resimli_klasor(metin)
        if klasor != self._klasor or degisti:
            self._klasor = klasor
            self._ciz()

    def al(self, metin: str) -> tuple:
        """(attachments, written paths that are NOT attached); empties the strip."""
        # One fresh look before sending. Silent: the panel lists what is
        # missing in a single line (dock.gonder).
        self._bakilan.clear()
        self.metni_tara(metin, sessiz=True)
        alinan = self.ekler
        var = {ekler.anahtar(e.yol) for e in alinan if e.yol}
        eksik = [y for y in ekler.yollar(metin) if ekler.anahtar(y) not in var]
        self.ekler = []
        self._klasor = ""
        self._ciz()
        return alinan, eksik

    def _cikar(self, ek) -> None:
        if ek in self.ekler:
            self.ekler.remove(ek)
        if ek.yol:
            self._atilan.add(ekler.anahtar(ek.yol))
        self._ciz()

    # -- drawing -----------------------------------------------------------

    def _ciz(self) -> None:
        while self._sira.count() > 1:
            w = self._sira.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for i, ek in enumerate(self.ekler):
            # AlignTop: even if the row were taller than the strip, the card
            # starts at its visible top edge (see _boyu_ayarla).
            self._sira.insertWidget(i, self._kart(ek), 0, QtCore.Qt.AlignTop)
        if self._klasor:
            # First in the row: behind a few attachments it was scrolled
            # out of sight.
            d = QtWidgets.QPushButton(
                f"Pick images from {os.path.basename(self._klasor) or self._klasor}…")
            d.setToolTip("Your message names this folder. Choose which images "
                         "in it to attach.\n" + self._klasor)
            d.clicked.connect(lambda *_, k=self._klasor: self.sec(k))
            d.setMinimumHeight(_KUCUK_RESIM + 4)      # as tall as a card
            self._sira.insertWidget(0, d, 0, QtCore.Qt.AlignTop)
        # Shown NOW, not when the event loop gets to it: a layout skips
        # hidden children, so the strip measured itself as 0 px high and the
        # attachments were invisible (seen in a rendered panel).
        for i in range(self._sira.count() - 1):
            self._sira.itemAt(i).widget().show()
        # The height comes BEFORE setVisible: showing lays out every parent
        # up to the main window at once, and a strip never shown before is
        # still Qt's default 480 px high. Measured: a 620 px main window grew
        # to 773 px for that moment and did not shrink back, so in full
        # screen the bottom of the panel went below the screen.
        self._boyu_ayarla()
        self.setVisible(bool(self.ekler or self._klasor))
        self._boyu_ayarla()

    def _kart(self, ek) -> QtWidgets.QFrame:
        k = QtWidgets.QFrame()
        k.setFrameShape(QtWidgets.QFrame.StyledPanel)
        k.setToolTip("\n".join(x for x in (ek.ad, ek.olcu, ek.yol) if x))
        s = QtWidgets.QHBoxLayout(k)
        s.setContentsMargins(4, 2, 2, 2)
        s.setSpacing(4)
        if ek.resim_mi:
            onizleme = QtWidgets.QLabel()
            onizleme.setPixmap(QtGui.QPixmap.fromImage(
                QtGui.QImage.fromData(ek.veri).scaled(
                    2 * _KUCUK_RESIM, _KUCUK_RESIM, QtCore.Qt.KeepAspectRatio,
                    QtCore.Qt.SmoothTransformation)))
            s.addWidget(onizleme)
        ad = QtWidgets.QLabel()
        ad.setTextFormat(QtCore.Qt.PlainText)
        ad.setText(ad.fontMetrics().elidedText(
            ek.ad, QtCore.Qt.ElideMiddle, _AD_GENISLIGI))
        ad.setMinimumHeight(_KUCUK_RESIM)
        s.addWidget(ad)
        sil = QtWidgets.QToolButton()
        sil.setText("×")
        sil.setAutoRaise(True)
        sil.setToolTip("Remove from the message")
        sil.clicked.connect(lambda *_: self._cikar(ek))
        s.addWidget(sil)
        return k

    def _boyu_ayarla(self) -> None:
        ipucu = self._ic.sizeHint()
        cubuk = (self.horizontalScrollBar().sizeHint().height()
                 if ipucu.width() > self.viewport().width() else 0)
        self.setFixedHeight(ipucu.height() + cubuk)
        # Lay the cards out again at the NEW height. The first card was placed
        # while the strip was still hidden and 480 px tall; it kept that
        # height, so its picture and name sat below the visible part.
        self._sira.invalidate()
        self._sira.activate()

    def resizeEvent(self, olay) -> None:
        super().resizeEvent(olay)
        self._boyu_ayarla()
