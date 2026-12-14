"""The "Backups" window: list, open a copy, open the folder."""

from __future__ import annotations

from pathlib import Path

from PySide import QtCore, QtGui, QtWidgets

from .. import config, kayitlar, log, yedekler


def _boyut(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, n // 1024)} KB"


class YedekPenceresi(QtWidgets.QDialog):
    def __init__(self, ust=None) -> None:
        super().__init__(ust)
        self.setWindowTitle("KediCAD backups")
        self.resize(520, 360)
        d = QtWidgets.QVBoxLayout(self)
        bilgi = QtWidgets.QLabel(
            "KediCAD keeps a copy of a document from before its first AI "
            "change. Opening one makes a new file; your current document and "
            "the backup stay as they are.")
        bilgi.setWordWrap(True)
        d.addWidget(bilgi)

        self.liste = QtWidgets.QTreeWidget()
        self.liste.setHeaderLabels(["Document", "Saved", "Size"])
        self.liste.setRootIsDecorated(False)
        self.liste.setAlternatingRowColors(True)
        for y in yedekler.listele():
            s = QtWidgets.QTreeWidgetItem(
                [y.belge, y.zaman.strftime("%Y-%m-%d  %H:%M"), _boyut(y.boyut)])
            s.setData(0, QtCore.Qt.UserRole, y)
            self.liste.addTopLevelItem(s)
        for i in range(3):
            self.liste.resizeColumnToContents(i)
        self.liste.itemDoubleClicked.connect(lambda *_: self._ac())
        self.liste.itemSelectionChanged.connect(self._dugmeyi_tazele)
        d.addWidget(self.liste, 1)

        alt = QtWidgets.QHBoxLayout()
        klasor = QtWidgets.QPushButton("Open folder")
        klasor.clicked.connect(self._klasor)
        self.btn_ac = QtWidgets.QPushButton("Open a copy...")
        self.btn_ac.setDefault(True)
        self.btn_ac.clicked.connect(self._ac)
        kapat = QtWidgets.QPushButton("Close")
        kapat.clicked.connect(self.reject)
        alt.addWidget(klasor)
        alt.addStretch(1)
        alt.addWidget(kapat)
        alt.addWidget(self.btn_ac)
        d.addLayout(alt)
        self._dugmeyi_tazele()

    def _secili(self):
        s = self.liste.selectedItems()
        return s[0].data(0, QtCore.Qt.UserRole) if s else None

    def _dugmeyi_tazele(self) -> None:
        self.btn_ac.setEnabled(self._secili() is not None)

    def _klasor(self) -> None:
        QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(str(config.yedek_dizini())))

    def _ac(self) -> None:
        y = self._secili()
        if y is None:
            return
        oneri = Path.home() / f"{y.belge}_backup_{y.zaman:%Y-%m-%d_%H%M}.FCStd"
        yol, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save the copy as", str(oneri), "FreeCAD document (*.FCStd)")
        if not yol:
            return
        try:
            yedekler.kopyala(y, yol)
        except OSError as e:
            log.uyari(f"could not copy the backup: {e}")
            QtWidgets.QMessageBox.warning(self, "KediCAD backups",
                                          f"Could not copy the backup:\n{e}")
            return
        doc, hata = kayitlar.belgeyi_ac(yol)
        if doc is None:
            QtWidgets.QMessageBox.warning(self, "KediCAD backups", hata)
            return
        self.accept()


def goster(ust=None) -> None:
    YedekPenceresi(ust).exec()
