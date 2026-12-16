"""Codex app-server v2 over stdio."""

from __future__ import annotations

import base64
import json
import time
import uuid

from PySide import QtCore

from .. import config, izin, locate
from .process import ClaudeProcess
from .transport import ClaudeTransport, SISTEM_SOZLESMESI, TurSonucu


class CodexTransport(ClaudeTransport):
    oturum_hazir = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc = ClaudeProcess(self)
        self._proc.satir.connect(self._satir)
        self._proc.bitti.connect(self._kapandi)
        self._proc.baslatilamadi.connect(self._hata)
        self._saat = QtCore.QTimer(self)
        self._saat.setSingleShot(True)
        self._saat.timeout.connect(lambda: self._hata("Codex timed out."))
        self._mesgul = False
        self._sira = 0
        self.yeni_oturum()

    def mesgul_mu(self):
        return self._mesgul

    def ayarlar_degisti(self):
        # Model and effort are sent on every turn.
        return True

    def yeni_oturum(self):
        self.kapat()
        # Keep a random log prefix before the server assigns a thread id.
        self.oturum = f"{uuid.uuid4()}-codex-"
        self._thread = ""

    def oturumu_surdur(self, oturum):
        self.kapat()
        self.oturum = oturum
        self._thread = oturum.partition("-codex-")[2]

    def kapat(self):
        if self._mesgul:
            self.iptal()
        else:
            self._proc.oldur()

    def iptal(self):
        if self._mesgul:
            self._hata("Codex request cancelled.")

    def _yaz(self, veri):
        self._proc.girdi_yaz(json.dumps(veri, ensure_ascii=False) + "\n")

    def _iste(self, metod, **parametreler):
        self._sira += 1
        self._beklenen = metod
        self._yaz({"id": self._sira, "method": metod, "params": parametreler})

    def tur_gonder(self, istem, gorsel=None):
        if self._mesgul:
            raise RuntimeError("The previous turn is still running.")
        self._mesgul = True
        self._baslangic = time.monotonic()
        self._sonuc = TurSonucu(model=config.model())
        self._efor = config.efor()
        self._tur = None
        self._akan_oge = None
        self._son_metin = ""
        self._girdi = [{"type": "text", "text": istem}]
        self.durum_degisti.emit("calisiyor")
        self.tur_basladi.emit()
        if not config.codex_mi() or not izin.verildi_mi():
            self._hata(izin.REDDEDILDI)
            return
        self._saat.start(config.zaman_asimi() * 1000)
        try:
            for png in (gorsel if isinstance(gorsel, list) else [gorsel]):
                if png:
                    veri = base64.b64encode(png).decode("ascii")
                    self._girdi.append({"type": "image", "url": "data:image/png;base64," + veri})
            if self._proc.calisiyor_mu():
                self._gonder()
                return
            self.asama.emit("baglaniyor")
            self._proc.baslat(str(locate.codex_exe()), [
                "app-server", "--listen", "stdio://",
                "-c", "features.shell_tool=false", "-c", "features.apps=false",
                "-c", "features.multi_agent=false", "-c", 'web_search="disabled"',
                "-c", "project_doc_max_bytes=0",
            ], str(config.calisma_dizini()))
            self._iste("initialize", clientInfo={"name": "kedicad", "version": "1.0"})
        except Exception as e:
            self._hata(str(e))

    def _oturum_ac(self):
        kilavuz = (config.calisma_dizini() / "CLAUDE.md").read_text(encoding="utf-8")
        ayar = dict(model=self._sonuc.model, cwd=str(config.calisma_dizini()),
                    sandbox="read-only", approvalPolicy="never",
                    baseInstructions="You are KediCAD inside FreeCAD. Do not use tools or "
                    "run commands. Return code for the host to execute.\n" +
                    kilavuz + "\n" + SISTEM_SOZLESMESI)
        if self._thread:
            self._iste("thread/resume", threadId=self._thread, excludeTurns=True, **ayar)
        else:
            self._iste("thread/start", **ayar)

    def _gonder(self):
        if not config.codex_mi() or not izin.verildi_mi():
            self._hata(izin.REDDEDILDI)
            return
        self.asama.emit("dusunuyor")
        self._iste("turn/start", threadId=self._thread, input=self._girdi,
                   model=self._sonuc.model, effort=self._efor)
        self._girdi = []

    def _yanit(self, sonuc):
        metod, self._beklenen = self._beklenen, None
        if metod == "initialize":
            self._yaz({"method": "initialized"})
            self._oturum_ac()
        elif metod in ("thread/start", "thread/resume"):
            self._thread = sonuc["thread"]["id"]
            if metod == "thread/start":
                self.oturum += self._thread
                self.oturum_hazir.emit(self.oturum)
            self._gonder()
        elif metod == "turn/start":
            self._tur = sonuc["turn"]["id"]

    def _satir(self, satir):
        if self._proc.kasitli_olduruldu_mu():
            return
        try:
            olay = json.loads(satir)
            if "id" in olay and "method" in olay:
                # Reject server tool requests.
                self._yaz({"id": olay["id"], "error": {
                    "code": -32601, "message": "Unsupported by KediCAD"}})
                return
            if not self._mesgul:
                return
            if "id" in olay:
                if olay["id"] != self._sira:
                    return
                self._saat.start()
                if "error" in olay:
                    self._hata(olay["error"]["message"])
                else:
                    self._yanit(olay["result"])
                return
            p = olay.get("params") or {}
            if not self._thread or p.get("threadId") != self._thread:
                return
            if self._tur and p.get("turnId", self._tur) != self._tur:
                return
            self._saat.start()
            self._olay(olay.get("method"), p)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError) as e:
            self._hata(f"Codex communication error: {e}")

    def _olay(self, metod, p):
        if metod == "item/agentMessage/delta":
            if self._akan_oge != p["itemId"]:
                self._akan_oge = p["itemId"]
                self.asama.emit("yaziyor")
            self.metin_parcasi.emit(p["delta"])
        elif metod == "item/completed":
            item = p["item"]
            # Only completed answers may become runnable code cards.
            if item["type"] == "agentMessage" and item.get("phase") in (None, "final_answer"):
                self._son_metin = item["text"]
        elif metod == "thread/tokenUsage/updated":
            kullanim = p["tokenUsage"]
            son = kullanim["last"]
            s = self._sonuc
            s.tk_onbellek_okuma = son["cachedInputTokens"]
            s.tk_girdi = max(0, son["inputTokens"] - s.tk_onbellek_okuma)
            s.tk_cikti = son["outputTokens"]
            s.ham = kullanim
        elif metod == "turn/completed":
            tur = p["turn"]
            if self._tur and tur["id"] != self._tur:
                return
            if tur["status"] != "completed":
                self._hata((tur.get("error") or {}).get("message") or "Codex could not finish the turn.")
            elif not self._son_metin:
                self._hata("Codex returned an empty reply.")
            else:
                self._bitir()

    def _kapandi(self, kod, stderr):
        if self._mesgul:
            self._hata(f"Codex exited ({kod}). {stderr[-500:]}")

    def _hata(self, mesaj):
        if self._mesgul:
            self._bitir(mesaj or "Codex error.")

    def _bitir(self, hata=""):
        self._saat.stop()
        self._mesgul = False
        if hata:
            self._proc.oldur()
        s = self._sonuc
        s.oturum = self.oturum
        s.sure_ms = int((time.monotonic() - self._baslangic) * 1000)
        s.hata_mi = bool(hata)
        s.aciklama = hata
        s.metin = "" if hata else self._son_metin
        self.durum_degisti.emit("bosta")
        self.tur_bitti.emit(s)
