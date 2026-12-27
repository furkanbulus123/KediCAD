"""Antigravity CLI (`agy`) persistent stream-json transport.

Runs a single `agy` process across turns with:
    --input-format stream-json --output-format stream-json

Isolation:
  --disable-slash-commands  no slash/skill expansion on user text
  --settings AGY_AYARLAR    strict toolPermission + deny rules for file,
                            shell, web, and MCP tools

Important wire details verified against `agy 1.6.4`:
  - Input messages are `{"event": "user", "message": {"content": "<text>"}}`.
    Only text content is supported; sending image blocks terminates the session.
  - Per-turn token usage is read from `step_update` (`step_type="agent_response"`,
    `state="DONE"`). In persistent multi-turn sessions `result.usage` and
    `result.duration_seconds` are cumulative across turns.
  - Switching model/effort kills the idle process and resumes via
    `--conversation <conversation_id>` on the next turn.
"""

from __future__ import annotations

import json
import time
import uuid

from PySide import QtCore

from .. import config, izin, locate, log
from .process import ClaudeProcess
from .transport import ClaudeTransport, TurSonucu, _brief_yolu

AGY_AYARLAR = {
    "toolPermission": "strict",
    "permissions": {
        "deny": [
            "read_file(*)",
            "write_file(*)",
            "command(*)",
            "read_url(*)",
            "execute_url(*)",
            "download_url(*)",
            "mcp(*)",
        ],
    },
}


def _int(val) -> int:
    try:
        return int(val or 0)
    except Exception:
        return 0


class AgyTransport(ClaudeTransport):
    """Persistent `agy` process over NDJSON stream-json."""

    oturum_hazir = QtCore.Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._proc = ClaudeProcess(self)
        self._proc.satir.connect(self._satir_geldi)
        self._proc.bitti.connect(self._bitti)
        self._proc.baslatilamadi.connect(self._baslatilamadi)

        self._saat = QtCore.QTimer(self)
        self._saat.setSingleShot(True)
        self._saat.timeout.connect(self._zaman_asimi)

        self._mesgul = False
        self._zaman_asti = False
        self._yeniden_baslat_gerek = False
        self._baslangic = 0.0
        self._metin_parcalari: list[str] = []
        self._son_satirlar: list[str] = []
        self._model = ""
        self._tk_girdi = 0
        self._tk_cikti = 0
        self._tk_onbellek_okuma = 0
        self._tk_son_istem = 0
        self._api_cagrisi = 0
        self.yeni_oturum()

    # -- public ------------------------------------------------------------

    def mesgul_mu(self) -> bool:
        return self._mesgul

    def ayarlar_degisti(self) -> bool:
        if self._mesgul:
            self._yeniden_baslat_gerek = True
            return False
        if self._proc.calisiyor_mu():
            self._proc.oldur()
        return True

    def yeni_oturum(self) -> None:
        self._saat.stop()
        if self._proc.calisiyor_mu():
            self._proc.oldur()
        self._mesgul = False
        self._yeniden_baslat_gerek = False
        self.oturum = f"{uuid.uuid4()}-agy-"
        self._conv_id = ""
        self._brief_gonderildi = False

    def oturumu_surdur(self, oturum: str) -> None:
        if not oturum:
            return
        self._saat.stop()
        if self._proc.calisiyor_mu():
            self._proc.oldur()
        self._mesgul = False
        self._yeniden_baslat_gerek = False
        self.oturum = oturum
        self._conv_id = oturum.partition("-agy-")[2]
        self._brief_gonderildi = bool(self._conv_id)

    def kapat(self) -> None:
        if self._mesgul:
            self.iptal()
        else:
            self._saat.stop()
            self._proc.oldur()

    def iptal(self) -> None:
        if not self._mesgul:
            return
        self.durum_degisti.emit("oluyor")
        self._saat.stop()
        self._proc.oldur()

    def tur_gonder(self, istem: str,
                   gorsel: "bytes | list[bytes] | None" = None) -> None:
        if self._mesgul:
            raise RuntimeError("the previous turn is still running")

        self._tur_sifirla()
        self._mesgul = True
        self._baslangic = time.monotonic()
        self.durum_degisti.emit("calisiyor")
        self.tur_basladi.emit()

        if config.saglayici() != "antigravity" or not izin.verildi_mi():
            self._bitir(hata_mi=True, aciklama=izin.REDDEDILDI)
            return

        giden_metin = istem
        if not self._brief_gonderildi and not self._conv_id:
            try:
                brief = _brief_yolu().read_text(encoding="utf-8")
            except Exception as e:
                self._bitir(hata_mi=True,
                            aciklama=f"could not read system brief: {e}")
                return
            giden_metin = (
                "<system_instructions>\n"
                "You are KediCAD inside FreeCAD. Do not call any tools, "
                "read/write files, or run shell commands. Return FreeCAD "
                "Python code blocks for the host to execute.\n\n"
                f"{brief}\n"
                "</system_instructions>\n\n"
                f"{istem}"
            )

        kareler = gorsel if isinstance(gorsel, (list, tuple)) else (
            [gorsel] if gorsel else [])
        if any(kareler):
            giden_metin += (
                "\n\n<note>Image attachment(s) could not be sent because "
                "Antigravity CLI headless stream-json input supports text "
                "only. Do not pretend you saw an image; ask the user for text "
                "measurements or descriptions if needed.</note>"
            )

        try:
            if not self._proc.calisiyor_mu():
                self.asama.emit("baglaniyor")
                exe = locate.agy_exe()
                self._proc.baslat(str(exe), self._argv(),
                                  str(config.calisma_dizini()))
            else:
                self.asama.emit("istek gonderildi")

            self._proc.girdi_yaz(json.dumps({
                "event": "user",
                "message": {"content": giden_metin},
            }, ensure_ascii=False) + "\n")
        except locate.BulunamadiHatasi as e:
            self._bitir(hata_mi=True, aciklama=str(e))
            return
        except Exception as e:
            self._bitir(hata_mi=True,
                        aciklama=f"could not send request to Antigravity: {e}")
            return

        self._saat.start(config.zaman_asimi() * 1000)

    # -- arguments ---------------------------------------------------------

    def _argv(self) -> list[str]:
        a = [
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--model", config.agy_model_adi(),
            "--effort", config.efor(),
            "--disable-slash-commands",
            "--settings", json.dumps(AGY_AYARLAR, separators=(",", ":")),
        ]
        if self._conv_id:
            a += ["--conversation", self._conv_id]
        return a

    def _tur_sifirla(self) -> None:
        self._zaman_asti = False
        self._metin_parcalari = []
        self._son_satirlar = []
        self._model = ""
        self._tk_girdi = 0
        self._tk_cikti = 0
        self._tk_onbellek_okuma = 0
        self._tk_son_istem = 0
        self._api_cagrisi = 0

    def _oturum_bagla(self, conv_id: str) -> None:
        conv_id = (conv_id or "").strip()
        if not conv_id:
            return
        self._conv_id = conv_id
        if self.oturum.endswith("-agy-"):
            self.oturum += conv_id
            self.oturum_hazir.emit(self.oturum)

    # -- stream parsing ----------------------------------------------------

    def _satir_geldi(self, s: str) -> None:
        if self._mesgul:
            self._saat.start(config.zaman_asimi() * 1000)
        self._son_satirlar = (self._son_satirlar + [s])[-40:]
        try:
            m = json.loads(s)
        except Exception:
            return
        if not isinstance(m, dict):
            return

        olay = m.get("event")
        if olay == "init":
            if m.get("conversation_id"):
                self._oturum_bagla(str(m["conversation_id"]))
            init = m.get("init") or {}
            if isinstance(init, dict) and init.get("model"):
                self._model = str(init["model"])
        elif olay == "step_update":
            self._adim_isle(m.get("step_update") or {})
        elif olay == "result":
            self._sonucu_isle(m.get("result") or {})

    def _adim_isle(self, su: dict) -> None:
        if not isinstance(su, dict):
            return
        if su.get("conversation_id") and not self._conv_id:
            self._oturum_bagla(str(su["conversation_id"]))

        st = su.get("step_type")
        if st == "user_input":
            self.asama.emit("dusunuyor")
        elif st == "agent_response":
            delta = su.get("text_delta") or ""
            if delta:
                if not self._metin_parcalari:
                    self.asama.emit("yaziyor")
                self._metin_parcalari.append(delta)
                self.metin_parcasi.emit(delta)
            if su.get("state") == "DONE" and isinstance(su.get("usage"), dict):
                kul = su["usage"]
                girdi = _int(kul.get("input_tokens"))
                cikti = _int(kul.get("output_tokens"))
                onbellek = _int(kul.get("cache_read_tokens"))
                dusunce = _int(kul.get("thinking_tokens"))
                self._tk_girdi += girdi
                self._tk_cikti += cikti
                self._tk_onbellek_okuma += onbellek
                self._api_cagrisi += 1
                if girdi or onbellek:
                    self._tk_son_istem = girdi + onbellek
                if dusunce:
                    self.dusunce_olcusu.emit(dusunce)

    def _sonucu_isle(self, res: dict) -> None:
        if not isinstance(res, dict):
            res = {}
        if res.get("conversation_id"):
            self._oturum_bagla(str(res["conversation_id"]))

        durum = str(res.get("status") or "")
        hata_mi = durum != "SUCCESS"
        metin = str(res.get("response") or "") or "".join(self._metin_parcalari)
        aciklama = (
            "" if not hata_mi else
            (str(res.get("error") or "") or metin
             or f"Antigravity exited with status {durum or 'UNKNOWN'}")
        )

        if not hata_mi:
            self._brief_gonderildi = True

        if self._api_cagrisi > 0:
            tk_girdi = self._tk_girdi
            tk_cikti = self._tk_cikti
            tk_onbellek_okuma = self._tk_onbellek_okuma
            tk_son_istem = self._tk_son_istem
        else:
            kul = res.get("usage") or {}
            if not isinstance(kul, dict):
                kul = {}
            tk_girdi = _int(kul.get("input_tokens"))
            tk_cikti = _int(kul.get("output_tokens"))
            tk_onbellek_okuma = _int(kul.get("cache_read_tokens"))
            tk_son_istem = tk_girdi + tk_onbellek_okuma

        self._bitir(
            hata_mi=hata_mi,
            metin="" if hata_mi else metin,
            aciklama=aciklama,
            model=self._model or config.agy_model_adi(),
            tk_girdi=tk_girdi,
            tk_cikti=tk_cikti,
            tk_onbellek_okuma=tk_onbellek_okuma,
            tk_son_istem=tk_son_istem,
            api_cagrisi=self._api_cagrisi,
            ham=res,
        )

    # -- ending ------------------------------------------------------------

    def _zaman_asimi(self) -> None:
        if not self._mesgul:
            return
        sn = config.zaman_asimi()
        log.uyari(f"no output from agy for {sn} s, closing the process")
        self._zaman_asti = True
        self._proc.oldur()

    def _baslatilamadi(self, mesaj: str) -> None:
        if self._mesgul:
            self._bitir(hata_mi=True,
                        aciklama=f"could not start Antigravity: {mesaj}")

    def _bitti(self, kod: int, stderr_kuyruk: str) -> None:
        self._saat.stop()
        if not self._mesgul:
            if kod != 0:
                log.uyari(f"the agy process exited while idle (code {kod})")
            return

        if self._zaman_asti:
            self._bitir(
                hata_mi=True,
                aciklama=f"No output from Antigravity for "
                         f"{config.zaman_asimi()} s; the process was closed.")
            return

        if self._proc.kasitli_olduruldu_mu():
            self._bitir(hata_mi=True, aciklama="cancelled")
            return

        kuyruk = (stderr_kuyruk or "").strip()
        aciklama = f"the agy process exited unexpectedly (code {kod})"
        if kuyruk:
            aciklama += f"\n{kuyruk[-1500:]}"
        elif self._son_satirlar:
            aciklama += "\nlast lines:\n" + "\n".join(self._son_satirlar[-5:])
        self._bitir(hata_mi=True, aciklama=aciklama)

    def _bitir(self, hata_mi: bool = False, metin: str = "", aciklama: str = "",
               model: str = "", tk_girdi: int = 0, tk_cikti: int = 0,
               tk_onbellek_okuma: int = 0, tk_son_istem: int = 0,
               api_cagrisi: int = 0, ham: dict | None = None) -> None:
        self._saat.stop()
        self._mesgul = False
        if self._yeniden_baslat_gerek:
            self._yeniden_baslat_gerek = False
            if self._proc.calisiyor_mu():
                self._proc.oldur()
        sure_ms = (int((time.monotonic() - self._baslangic) * 1000)
                   if self._baslangic else 0)
        self.durum_degisti.emit("bosta")
        self.tur_bitti.emit(TurSonucu(
            oturum=self.oturum,
            hata_mi=hata_mi,
            metin=metin,
            model=model or config.agy_model_adi(),
            sure_ms=sure_ms,
            aciklama=aciklama,
            ham=ham or {},
            tk_girdi=tk_girdi,
            tk_cikti=tk_cikti,
            tk_onbellek_okuma=tk_onbellek_okuma,
            tk_son_istem=tk_son_istem,
            api_cagrisi=api_cagrisi,
        ))
