"""Hermes Agent CLI transport (`hermes chat --format stream-json`).

Hermes runs one turn per process and stores the conversation on its own side
(via `--resume <session_id>`). To stay free of stdin EOF / argv-length issues
with `ClaudeProcess` (which keeps stdin open), each prompt is written to a
private 0o600 temporary file inside `config.gecici_dizini()` and passed via
`--query-file <path>`, then deleted when the turn ends.

Isolation on turn 1:
  --ignore-rules    skip AGENTS.md, SOUL.md, memory, preloaded skills
  -t ""             disable all toolsets
  --max-turns 1     single assistant response, no tool loop
  --source tool     keep KediCAD turns out of human session pickers
  --in <workspace>  pin session working directory
  --reasoning <lvl> effort level from config.efor()

On turn 2+ (`--resume <session_id>`), creation policy flags are NOT repeated:
Hermes's gateway freezes creation policy on session creation and rejects
conflicting overrides on resume.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
import uuid
from pathlib import Path

from PySide import QtCore

from .. import config, izin, locate, log
from .process import ClaudeProcess
from .transport import ClaudeTransport, TurSonucu, _brief_yolu


def _int(val) -> int:
    try:
        return int(val or 0)
    except Exception:
        return 0


def hermes_config_yolu() -> Path:
    """Path to Hermes's config.yaml (respects HERMES_HOME if set)."""
    ev = os.environ.get("HERMES_HOME", "").strip()
    kok = Path(ev).expanduser() if ev else (Path.home() / ".hermes")
    return kok / "config.yaml"


def _yaml_oku(yol: Path) -> dict:
    if not yol.is_file():
        return {}
    try:
        import yaml

        veri = yaml.safe_load(yol.read_text(encoding="utf-8", errors="replace"))
        return veri if isinstance(veri, dict) else {}
    except Exception:
        return {}


def hermes_modelleri(config_yolu: Path | None = None) -> list[dict]:
    """Lists selectable Hermes models/aliases from ~/.hermes/config.yaml.

    Always returns at least the Default entry (`model="", provider=""`).
    Never raises — a missing/unreadable config or absent PyYAML falls back to
    the single Default entry.
    """
    yol = Path(config_yolu) if config_yolu is not None else hermes_config_yolu()
    cfg = _yaml_oku(yol)

    mcfg = cfg.get("model") if isinstance(cfg.get("model"), dict) else {}
    varsayilan_m = str(mcfg.get("default") or "").strip()
    varsayilan_p = str(mcfg.get("provider") or "").strip()

    if varsayilan_m:
        v_etiket = f"Default ({varsayilan_m})"
        v_ipucu = (f"Hermes default: {varsayilan_m}"
                   + (f" ({varsayilan_p})" if varsayilan_p else "")
                   + f"\nFrom {yol}")
    else:
        v_etiket = "Default"
        v_ipucu = f"Uses Hermes CLI's configured default model.\nConfig: {yol}"

    liste: list[dict] = [{
        "model": "",
        "provider": "",
        "etiket": v_etiket,
        "ipucu": v_ipucu,
        "grup": "default",
    }]
    gorulen: set[tuple[str, str]] = {("", "")}
    if varsayilan_m and varsayilan_p:
        gorulen.add((varsayilan_p, varsayilan_m))

    def _ekle(model_adi: str, saglayici_adi: str, etiket: str, ipucu: str,
              grup: str) -> None:
        m = (model_adi or "").strip()
        p = (saglayici_adi or "").strip()
        if not m or (p, m) in gorulen:
            return
        gorulen.add((p, m))
        liste.append({
            "model": m,
            "provider": p,
            "etiket": etiket,
            "ipucu": ipucu,
            "grup": grup,
        })

    # 1) Direct aliases (`model_aliases:` wins over `model.aliases:`)
    for kaynak in (cfg.get("model_aliases"), mcfg.get("aliases")):
        if not isinstance(kaynak, dict):
            continue
        for ad, hedef in kaynak.items():
            alias = str(ad or "").strip()
            if not alias:
                continue
            if isinstance(hedef, dict):
                hm = str(hedef.get("model") or "").strip()
                hp = str(hedef.get("provider") or "").strip()
                tanim = f"{hp}/{hm}" if (hp and hm) else (hm or hp or alias)
            else:
                tanim = str(hedef or "").strip()
            if not tanim:
                continue
            _ekle(alias, "", f"{alias} (alias)",
                  f"Hermes alias '{alias}' → {tanim}", "alias")

    # 2) User-defined providers (`providers:` dict keyed by slug)
    saglayicilar = cfg.get("providers")
    if isinstance(saglayicilar, dict):
        for slug, pcfg in saglayicilar.items():
            if not isinstance(pcfg, dict):
                continue
            s_slug = str(slug or "").strip()
            if not s_slug:
                continue
            s_ad = str(pcfg.get("name") or s_slug).strip()
            varsay = str(pcfg.get("default_model") or "").strip()
            modeller: list[str] = []
            if varsay:
                modeller.append(varsay)
            ham_liste = pcfg.get("models")
            if isinstance(ham_liste, list):
                for oge in ham_liste:
                    ad = (str(oge.get("id") or oge.get("name") or "").strip()
                          if isinstance(oge, dict) else str(oge or "").strip())
                    if ad and ad not in modeller:
                        if "embed" in ad.lower() and ad != varsay:
                            continue
                        modeller.append(ad)
            for m in modeller:
                _ekle(m, s_slug, f"{m} · {s_slug}",
                      f"{s_ad} ({s_slug})\nModel: {m}", "provider")

    # 3) Legacy / list-shaped `custom_providers:`
    ozel = cfg.get("custom_providers")
    if isinstance(ozel, list):
        for oge in ozel:
            if not isinstance(oge, dict):
                continue
            s_slug = str(oge.get("slug") or oge.get("name") or "").strip()
            m = str(oge.get("model") or oge.get("default_model") or "").strip()
            if s_slug and m:
                _ekle(m, s_slug, f"{m} · {s_slug}",
                      f"{s_slug}\nModel: {m}", "provider")

    # 4) Fallback providers
    yedekler = cfg.get("fallback_providers")
    if isinstance(yedekler, list):
        for oge in yedekler:
            if not isinstance(oge, dict):
                continue
            m = str(oge.get("model") or "").strip()
            p = str(oge.get("provider") or "").strip()
            if m:
                et = f"{m} · {p}" if p else m
                _ekle(m, p, et, f"Hermes fallback ({p or 'auto'})\nModel: {m}",
                      "fallback")

    return liste


class HermesTransport(ClaudeTransport):
    """Talks to the local Hermes Agent CLI via JSONL stream-json output."""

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
        self._baslangic = 0.0
        self._metin_parcalari: list[str] = []
        self._son_satirlar: list[str] = []
        self._model = ""
        self._sorgu_dosyasi: Path | None = None
        self.yeni_oturum()

    # -- public ------------------------------------------------------------

    def mesgul_mu(self) -> bool:
        return self._mesgul

    def ayarlar_degisti(self) -> bool:
        return not self._mesgul

    def yeni_oturum(self) -> None:
        self._saat.stop()
        if self._proc.calisiyor_mu():
            self._proc.oldur()
        self._mesgul = False
        self._dosyayi_sil()
        self.oturum = f"{uuid.uuid4()}-hermes-"
        self._hermes_session = ""

    def oturumu_surdur(self, oturum: str) -> None:
        if not oturum:
            return
        self._saat.stop()
        if self._proc.calisiyor_mu():
            self._proc.oldur()
        self._mesgul = False
        self._dosyayi_sil()
        self.oturum = oturum
        self._hermes_session = oturum.partition("-hermes-")[2]

    def kapat(self) -> None:
        if self._mesgul:
            self.iptal()
        else:
            self._saat.stop()
            self._proc.oldur()
            self._dosyayi_sil()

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

        # Shut down any leftover process from the previous turn while
        # _mesgul is still False, so its finished signal cannot cancel this turn.
        if self._proc.calisiyor_mu():
            self._proc.oldur()

        self._sonuc_hazirla()
        self._mesgul = True
        self._baslangic = time.monotonic()
        self.durum_degisti.emit("calisiyor")
        self.tur_basladi.emit()

        if config.saglayici() != "hermes" or not izin.verildi_mi():
            self._bitir(hata_mi=True, aciklama=izin.REDDEDILDI)
            return

        kareler = gorsel if isinstance(gorsel, (list, tuple)) else (
            [gorsel] if gorsel else [])
        if any(kareler):
            istem = (
                istem + "\n\n<note>Image attachment(s) could not be sent because "
                "Hermes CLI headless stream-json mode does not accept images. "
                "Do not pretend you saw an image; ask the user for text "
                "measurements or descriptions if needed.</note>"
            )

        try:
            self.asama.emit("baglaniyor")
            exe = locate.hermes_exe()
            brief = _brief_yolu().read_text(encoding="utf-8")
            sorgu_yolu = self._sorgu_yaz(istem)
            self._sorgu_dosyasi = sorgu_yolu
            self._proc.ek_ortam = {"HERMES_EPHEMERAL_SYSTEM_PROMPT": brief}
            self._proc.baslat(str(exe), self._argv(sorgu_yolu),
                              str(config.calisma_dizini()))
        except locate.BulunamadiHatasi as e:
            self._bitir(hata_mi=True, aciklama=str(e))
            return
        except Exception as e:
            self._bitir(hata_mi=True, aciklama=f"could not start Hermes: {e}")
            return

        self.asama.emit("dusunuyor")
        self._saat.start(config.zaman_asimi() * 1000)

    # -- arguments & temp file ---------------------------------------------

    def _argv(self, query_path: Path) -> list[str]:
        if self._hermes_session:
            return [
                "chat",
                "--query-file", str(query_path),
                "--format", "stream-json",
                "--resume", self._hermes_session,
            ]
        a = [
            "chat",
            "--query-file", str(query_path),
            "--format", "stream-json",
            "--ignore-rules",
            "-t", "",
            "--max-turns", "1",
            "--source", "tool",
            "--in", str(config.calisma_dizini()),
            "--reasoning", config.efor(),
        ]
        hm = config.hermes_model()
        if hm:
            a += ["-m", hm]
        hp = config.hermes_provider()
        if hp:
            a += ["--provider", hp]
        return a

    def _sorgu_yaz(self, istem: str) -> Path:
        self._dosyayi_sil()
        fd, yol_str = tempfile.mkstemp(
            prefix="hermes_prompt_", suffix=".txt",
            dir=str(config.gecici_dizini()))
        yol = Path(yol_str)
        try:
            try:
                os.chmod(yol, 0o600)
            except OSError:
                pass
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(istem)
        except Exception:
            try:
                yol.unlink()
            except OSError:
                pass
            raise
        return yol

    def _dosyayi_sil(self) -> None:
        yol = self._sorgu_dosyasi
        self._sorgu_dosyasi = None
        if yol is None:
            return
        try:
            yol.unlink()
        except OSError:
            pass

    def _sonuc_hazirla(self) -> None:
        self._zaman_asti = False
        self._metin_parcalari = []
        self._son_satirlar = []
        self._model = ""

    def _oturum_bagla(self, sid: str) -> None:
        sid = (sid or "").strip()
        if not sid or self._hermes_session:
            return
        self._hermes_session = sid
        if self.oturum.endswith("-hermes-"):
            self.oturum += sid
            self.oturum_hazir.emit(self.oturum)

    # -- stream parsing ----------------------------------------------------

    def _satir_geldi(self, s: str) -> None:
        if not self._mesgul:
            return
        self._saat.start(config.zaman_asimi() * 1000)
        self._son_satirlar = (self._son_satirlar + [s])[-40:]
        try:
            m = json.loads(s)
        except Exception:
            return
        if not isinstance(m, dict):
            return

        tip = m.get("type")
        if tip == "system" and m.get("subtype") == "init":
            if m.get("model"):
                self._model = str(m["model"])
            if m.get("session_id"):
                self._oturum_bagla(str(m["session_id"]))
        elif tip == "text":
            parca = str(m.get("text") or "")
            if parca:
                if not self._metin_parcalari:
                    self.asama.emit("yaziyor")
                self._metin_parcalari.append(parca)
                self.metin_parcasi.emit(parca)
        elif tip == "result":
            self._sonucu_isle(m)

    def _sonucu_isle(self, m: dict) -> None:
        sid = str(m.get("session_id") or "")
        if sid:
            self._oturum_bagla(sid)

        exit_code = _int(m.get("exit_code"))
        err = str(m.get("error") or "")
        hata_mi = (exit_code != 0) or bool(err)
        metin = str(m.get("text") or "") or "".join(self._metin_parcalari)

        tok = m.get("tokens") or {}
        if not isinstance(tok, dict):
            tok = {}
        tk_girdi = _int(tok.get("input"))
        tk_cikti = _int(tok.get("output"))
        tk_onbellek_okuma = _int(tok.get("cache_read"))
        tk_onbellek_yazma = _int(tok.get("cache_write"))
        tk_son_istem = tk_girdi + tk_onbellek_okuma + tk_onbellek_yazma

        model_adi = self._model or config.hermes_model() or "hermes"
        sure_ms = (_int(m.get("duration_ms"))
                   or int((time.monotonic() - self._baslangic) * 1000))
        aciklama = "" if not hata_mi else (err or metin or "Hermes error.")

        self._bitir(
            hata_mi=hata_mi,
            metin="" if hata_mi else metin,
            aciklama=aciklama,
            model=model_adi,
            sure_ms=sure_ms,
            tk_girdi=tk_girdi,
            tk_cikti=tk_cikti,
            tk_onbellek_okuma=tk_onbellek_okuma,
            tk_onbellek_yazma=tk_onbellek_yazma,
            tk_son_istem=tk_son_istem,
            ham=m,
        )

    # -- ending ------------------------------------------------------------

    def _zaman_asimi(self) -> None:
        if not self._mesgul:
            return
        sn = config.zaman_asimi()
        log.uyari(f"no output from hermes for {sn} s, closing the process")
        self._zaman_asti = True
        self._proc.oldur()

    def _baslatilamadi(self, mesaj: str) -> None:
        if self._mesgul:
            self._bitir(hata_mi=True,
                        aciklama=f"could not start Hermes: {mesaj}")

    def _bitti(self, kod: int, stderr_kuyruk: str) -> None:
        self._saat.stop()
        if not self._mesgul:
            self._dosyayi_sil()
            if kod != 0 and not self._proc.kasitli_olduruldu_mu():
                log.uyari(f"the hermes process exited after turn (code {kod})")
            return

        if self._zaman_asti:
            self._bitir(
                hata_mi=True,
                aciklama=f"No output from hermes for {config.zaman_asimi()} s; "
                         "the process was closed.")
            return

        if self._proc.kasitli_olduruldu_mu():
            self._bitir(hata_mi=True, aciklama="cancelled")
            return

        kuyruk = (stderr_kuyruk or "").strip()
        aciklama = f"the hermes process exited unexpectedly (code {kod})"
        if kuyruk:
            aciklama += f"\n{kuyruk[-1500:]}"
        elif self._son_satirlar:
            aciklama += "\nlast lines:\n" + "\n".join(self._son_satirlar[-5:])
        self._bitir(hata_mi=True, aciklama=aciklama)

    def _bitir(self, hata_mi: bool = False, metin: str = "", aciklama: str = "",
               model: str = "", sure_ms: int = 0, tk_girdi: int = 0,
               tk_cikti: int = 0, tk_onbellek_okuma: int = 0,
               tk_onbellek_yazma: int = 0, tk_son_istem: int = 0,
               ham: dict | None = None) -> None:
        self._saat.stop()
        self._mesgul = False
        self._dosyayi_sil()
        if not sure_ms and self._baslangic:
            sure_ms = int((time.monotonic() - self._baslangic) * 1000)
        self.durum_degisti.emit("bosta")
        self.tur_bitti.emit(TurSonucu(
            oturum=self.oturum,
            hata_mi=hata_mi,
            metin=metin,
            model=model or config.hermes_model() or "hermes",
            sure_ms=sure_ms,
            aciklama=aciklama,
            ham=ham or {},
            tk_girdi=tk_girdi,
            tk_cikti=tk_cikti,
            tk_onbellek_okuma=tk_onbellek_okuma,
            tk_onbellek_yazma=tk_onbellek_yazma,
            tk_son_istem=tk_son_istem,
        ))
