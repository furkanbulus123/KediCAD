"""Offline tests for Hermes Agent CLI and Antigravity CLI (agy) providers.

Runs headless with FreeCAD's Python + QT_QPA_PLATFORM=offscreen; never calls
the network or spawns real CLI binaries.

    freecadcmd tests/test_hermes_agy_fc.py
"""

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["KEDICAD_LOG_DIR"] = os.path.join(KOK, "tests", "_gunlukler")

RAPOR = os.path.join(KOK, "tests", "_son_hermes_agy.txt")
open(RAPOR, "w", encoding="utf-8").close()

gecti = basarisiz = 0


def _yaz(m):
    try:
        print(m)
    except Exception:
        pass
    with open(RAPOR, "a", encoding="utf-8") as f:
        f.write(str(m) + "\n")


def kontrol(ad, kosul, ek=""):
    global gecti, basarisiz
    if kosul:
        gecti += 1
        _yaz("  OK   %s" % ad)
    else:
        basarisiz += 1
        _yaz("  HATA %s   %s" % (ad, str(ek)[:400]))


def bolum(ad):
    _yaz("")
    _yaz("--- %s %s" % (ad, "-" * max(0, 56 - len(ad))))


from PySide import QtCore, QtWidgets

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["t"])

from kedicad import commands, config, izin, kayitlar, locate
from kedicad.conversation import ConversationController
from kedicad.sohbet_log import SohbetGunlugu
from kedicad.transport.antigravity import AGY_AYARLAR, AgyTransport
from kedicad.transport.hermes import HermesTransport, hermes_modelleri
from kedicad.transport.transport import TurSonucu
from kedicad.ui import dock as _dock

_depo = {}
_asil = (config.metin, config.yaz, locate.hermes_exe, locate.agy_exe)
config.metin = lambda ad: _depo.get(ad, config.VARSAYILAN.get(ad, ""))
config.yaz = lambda ad, d: _depo.__setitem__(ad, d)

try:
    # ------------------------------------------------------------ 1. config
    bolum("1) config — saglayicilar ve model tablosu")
    kontrol("opus ve sonnet hala ilk iki sirada",
            [m[0] for m in config.MODELLER[:2]] == ["opus", "sonnet"],
            [m[0] for m in config.MODELLER[:2]])
    kontrol("tum kisa etiketler <= 8 karakter",
            all(len(m[1]) <= 8 for m in config.MODELLER),
            [(m[0], m[1]) for m in config.MODELLER])
    for model_id, beklenilen in (
        ("opus", "claude"),
        ("sonnet", "claude"),
        ("gpt-6.2-sol", "codex"),
        ("hermes", "hermes"),
        ("agy:gemini-4-neon", "antigravity"),
        ("agy:gemini-4-carbon", "antigravity"),
        ("agy:gemini-4-hydrogen", "antigravity"),
    ):
        _depo["Model"] = model_id
        kontrol(f"saglayici({model_id}) == {beklenilen}",
                config.saglayici() == beklenilen, config.saglayici())
    _depo["Model"] = "agy:gemini-4-neon"
    kontrol("agy_model_adi on eki kaldiriyor",
            config.agy_model_adi() == "gemini-4-neon", config.agy_model_adi())
    kontrol("hermes_mi ve agy_mi dogru",
            config.agy_mi() is True and config.hermes_mi() is False
            and config.codex_mi() is False)
    _depo["Model"] = "hermes"
    kontrol("hermes_mi True", config.hermes_mi() is True and config.agy_mi() is False)
    _depo["Model"] = "uydurma"
    kontrol("gecersiz model opus'a duser", config.model() == "opus", config.model())

    # ------------------------------------------------------------ 2. izin
    bolum("2) izin — dort saglayici icin ayri izin")
    _depo.clear()
    izin.geri_al()
    kontrol("baslangicta herhangi_biri_verildi_mi False",
            izin.herhangi_biri_verildi_mi() is False)

    _depo["Model"] = "hermes"
    kontrol("hermes izin metni dogru",
            "Hermes Agent CLI" in izin.soru_metni()
            and "--ignore-rules" in izin.soru_metni())
    izin.ver()
    kontrol("hermes izni verildi", izin.verildi_mi() is True)
    kontrol("IzniGeriAl hermes izninde aktif",
            commands.IzniGeriAl().IsActive() is True)

    _depo["Model"] = "agy:gemini-4-hydrogen"
    kontrol("hermes izni antigravity'ye sizmiyor", izin.verildi_mi() is False)
    kontrol("antigravity izin metni dogru",
            "Antigravity CLI" in izin.soru_metni()
            and "strict permission mode" in izin.soru_metni())
    izin.ver()
    kontrol("antigravity izni verildi", izin.verildi_mi() is True)

    _depo["Model"] = "opus"
    kontrol("claude hala izinsiz", izin.verildi_mi() is False)
    izin.geri_al()
    kontrol("geri_al dort anahtari da temizliyor",
            not any(_depo.get(k) for k in ("Consent", "CodexConsent",
                                           "HermesConsent", "AgyConsent"))
            and izin.herhangi_biri_verildi_mi() is False)
    kontrol("IzniGeriAl izin yokken pasif",
            commands.IzniGeriAl().IsActive() is False)

    # ------------------------------------------------------------ 3. locate
    bolum("3) locate — HermesExe ve AgyExe")
    tmp_bin = Path(tempfile.mkdtemp(prefix="kedicad_bin_"))
    fake_h = tmp_bin / "hermes"
    fake_a = tmp_bin / "agy"
    fake_h.write_text("#!/bin/sh\necho HermesTest 1.0\n", encoding="utf-8")
    fake_a.write_text("#!/bin/sh\necho 1.6.4\n", encoding="utf-8")
    os.chmod(fake_h, 0o755)
    os.chmod(fake_a, 0o755)

    _depo["HermesExe"] = str(fake_h)
    _depo["AgyExe"] = str(fake_a)
    # Restore real resolvers for override check
    locate.hermes_exe = _asil[2]
    locate.agy_exe = _asil[3]
    kontrol("HermesExe elle ayari bulunuyor",
            locate.hermes_exe(yeniden=True) == fake_h)
    kontrol("AgyExe elle ayari bulunuyor",
            locate.agy_exe(yeniden=True) == fake_a)
    kontrol("saglayici_surum(hermes) surum donuyor",
            locate.saglayici_surum("hermes") == "Hermes HermesTest 1.0",
            locate.saglayici_surum("hermes"))
    kontrol("saglayici_surum(antigravity) surum donuyor",
            locate.saglayici_surum("antigravity") == "Antigravity 1.6.4",
            locate.saglayici_surum("antigravity"))
    kontrol("saglayici_surum(codex) Codex CLI donuyor",
            locate.saglayici_surum("codex") == "Codex CLI")

    locate.hermes_exe = lambda yeniden=False: fake_h
    locate.agy_exe = lambda yeniden=False: fake_a

    # ------------------------------------------------------------ 4. HermesTransport
    bolum("4) HermesTransport — izole tur 1, resume tur 2, hata, resim, iptal")
    _depo["Model"] = "hermes"
    _depo["Efor"] = "low"
    izin.geri_al()

    ht = HermesTransport()
    h_biten = []
    h_parca = []
    h_oturum = []
    h_acilis = []
    h_sorgu_icerik = []
    ht.tur_bitti.connect(h_biten.append)
    ht.metin_parcasi.connect(h_parca.append)
    ht.oturum_hazir.connect(h_oturum.append)

    def _fake_h_start(exe, argv, cwd):
        qidx = argv.index("--query-file") + 1
        qp = Path(argv[qidx])
        h_sorgu_icerik.append((qp, qp.read_text(encoding="utf-8"), os.stat(qp).st_mode & 0o777))
        h_acilis.append((exe, list(argv), cwd, dict(ht._proc.ek_ortam)))

    ht._proc.baslat = _fake_h_start
    ht._proc.calisiyor_mu = lambda: False
    ht._proc.oldur = lambda: None

    # Consent gate
    ht.tur_gonder("merhaba")
    kontrol("hermes izinsiz turu reddediyor",
            len(h_biten) == 1 and h_biten[0].hata_mi
            and h_biten[0].aciklama == izin.REDDEDILDI and not h_acilis)

    # Turn 1 with image attachment (honest note)
    h_biten.clear()
    izin.ver()
    ht.tur_gonder("selam", gorsel=b"\x89PNGfake")
    kontrol("hermes tur 1 baslatildi", len(h_acilis) == 1)
    argv1 = h_acilis[0][1]
    env1 = h_acilis[0][3]
    qp1, txt1, mode1 = h_sorgu_icerik[0]
    kontrol("hermes tur 1 yalitim bayraklari var",
            all(x in argv1 for x in ("--ignore-rules", "-t", "", "--max-turns", "1",
                                     "--source", "tool", "--in", "--reasoning", "low"))
            and "--format" in argv1 and "stream-json" in argv1, argv1)
    kontrol("hermes ephemeral system prompt enjekte edildi",
            "KediCAD" in env1.get("HERMES_EPHEMERAL_SYSTEM_PROMPT", ""))
    kontrol("hermes gecici prompt dosyasi 0600 (Unix)",
            os.name == "nt" or mode1 == 0o600, oct(mode1))
    kontrol("hermes resim icin durust not ekliyor",
            "does not accept images" in txt1)

    ht._satir_geldi(json.dumps({"type": "system", "subtype": "init", "model": "deepseek-v4", "session_id": ""}))
    ht._satir_geldi("not json noise")
    ht._satir_geldi(json.dumps({"type": "text", "text": "Mer"}))
    ht._satir_geldi(json.dumps({"type": "text", "text": "haba"}))
    ht._satir_geldi(json.dumps({
        "type": "result",
        "session_id": "local-abc123",
        "exit_code": 0,
        "text": "Merhaba",
        "tokens": {"input": 100, "output": 20, "cache_read": 50, "cache_write": 0},
        "duration_ms": 1234,
    }))
    kontrol("hermes parcalar birikti", "".join(h_parca) == "Merhaba", h_parca)
    kontrol("hermes oturum_hazir yayildi",
            len(h_oturum) == 1 and h_oturum[0].endswith("-hermes-local-abc123"), h_oturum)
    kontrol("hermes gecici prompt dosyasi silindi", not qp1.exists())
    kontrol("hermes token ve sure dogru",
            len(h_biten) == 1 and not h_biten[0].hata_mi
            and h_biten[0].tk_girdi == 100 and h_biten[0].tk_onbellek_okuma == 50
            and h_biten[0].tk_cikti == 20 and h_biten[0].tk_baglam == 150
            and h_biten[0].sure_ms == 1234 and h_biten[0].model == "deepseek-v4")

    # Turn 2 (--resume without creation flags!) — simulate turn 1 process still exiting
    h_biten.clear()
    _old_running = [True]
    ht._proc.calisiyor_mu = lambda: _old_running[0]
    def _fake_oldur():
        _old_running[0] = False
        ht._proc.kasitli_olduruldu_mu = lambda: True
        ht._bitti(15, "")
    ht._proc.oldur = _fake_oldur
    ht.tur_gonder("devam")
    ht._proc.calisiyor_mu = lambda: False
    ht._proc.oldur = lambda: None
    ht._proc.kasitli_olduruldu_mu = lambda: False
    kontrol("hermes onceki surec kapanirken tur 2 iptal olmuyor",
            ht.mesgul_mu() is True and not h_biten and len(h_acilis) == 2,
            (ht.mesgul_mu(), h_biten, len(h_acilis)))
    argv2 = h_acilis[1][1]
    kontrol("hermes tur 2 --resume kullaniyor",
            "--resume" in argv2 and "local-abc123" in argv2, argv2)
    kontrol("hermes tur 2 olusturma bayraklarini TEKRARLAMIYOR",
            all(f not in argv2 for f in ("--ignore-rules", "-t", "--max-turns",
                                        "--source", "--in", "--reasoning", "-m", "--provider")),
            argv2)

    # Error result
    ht._satir_geldi(json.dumps({
        "type": "result", "session_id": "local-abc123",
        "exit_code": 1, "error": "boom", "text": "",
    }))
    kontrol("hermes hata sonucu dogru islendi",
            len(h_biten) == 1 and h_biten[0].hata_mi and h_biten[0].aciklama == "boom")

    # Cancel cleans up temp file
    h_biten.clear()
    ht.tur_gonder("iptal et")
    qp3 = h_sorgu_icerik[-1][0]
    ht._proc.kasitli_olduruldu_mu = lambda: True
    ht.iptal()
    ht._bitti(15, "")
    kontrol("hermes iptal calisti ve gecici dosya silindi",
            len(h_biten) == 1 and h_biten[0].hata_mi
            and h_biten[0].aciklama == "cancelled" and not qp3.exists())

    # ------------------------------------------------------------ 4b. Hermes model discovery
    bolum("4b) hermes_modelleri — config.yaml ayristirma")
    tmp_hcfg = Path(tempfile.mkdtemp(prefix="kedicad_hcfg_")) / "config.yaml"
    tmp_hcfg.write_text(
        "model:\n"
        "  default: deepseek-v4.1-flash:1214\n"
        "  provider: ollama-cloud\n"
        "  aliases:\n"
        "    strata: precision-strata/qwen3.8-flash-next-iq3_s\n"
        "    gemini: gemini/gemini-4-hydrogen\n"
        "providers:\n"
        "  precision-strata:\n"
        "    name: Precision Strata\n"
        "    default_model: qwen3.8-flash-next-iq3_s\n"
        "    models:\n"
        "      - qwen3.8-flash-next-iq3_s\n"
        "      - nomic-embed-text:latest\n"
        "  ollama-launch:\n"
        "    name: Ollama\n"
        "    default_model: gemma4:e2b\n"
        "fallback_providers:\n"
        "  - provider: precision-lab\n"
        "    model: qwen4-35b-a3b-q4km\n",
        encoding="utf-8",
    )
    hm_liste = hermes_modelleri(tmp_hcfg)
    kontrol("ilk oge Default ve varsayilan modeli gosteriyor",
            hm_liste[0]["model"] == "" and hm_liste[0]["provider"] == ""
            and "deepseek-v4.1-flash:1214" in hm_liste[0]["etiket"], hm_liste[0])
    kontrol("aliaslar eklendi (provider bos — hermes cozer)",
            any(x["model"] == "strata" and x["provider"] == "" for x in hm_liste)
            and any(x["model"] == "gemini" and x["provider"] == "" for x in hm_liste),
            hm_liste)
    kontrol("saglayici modelleri eklendi",
            any(x["model"] == "qwen3.8-flash-next-iq3_s" and x["provider"] == "precision-strata"
                for x in hm_liste)
            and any(x["model"] == "gemma4:e2b" and x["provider"] == "ollama-launch"
                    for x in hm_liste), hm_liste)
    kontrol("embed-only modeller atlandi",
            all("nomic-embed" not in x["model"] for x in hm_liste), hm_liste)
    kontrol("fallback saglayici eklendi",
            any(x["model"] == "qwen4-35b-a3b-q4km" and x["provider"] == "precision-lab"
                for x in hm_liste), hm_liste)
    kontrol("olmayan config.yaml patlamiyor, Default donuyor",
            len(hermes_modelleri(tmp_hcfg.parent / "yok.yaml")) == 1)

    # Verify -m and --provider flags are emitted when HermesModel/HermesProvider set
    config.hermes_hedef_ayarla("qwen3.8-flash-next-iq3_s", "precision-strata")
    ht_sel = HermesTransport()
    argv_sel = ht_sel._argv(Path("/tmp/q.txt"))
    kontrol("HermesModel ve HermesProvider komut satirina gidiyor",
            "-m" in argv_sel and argv_sel[argv_sel.index("-m") + 1] == "qwen3.8-flash-next-iq3_s"
            and "--provider" in argv_sel
            and argv_sel[argv_sel.index("--provider") + 1] == "precision-strata", argv_sel)
    config.hermes_hedef_ayarla("", "")

    # ------------------------------------------------------------ 5. AgyTransport
    bolum("5) AgyTransport — kalici stream-json, token ayrimi, resim, yeniden baslatma")
    _depo["Model"] = "agy:gemini-4-hydrogen"
    _depo["Efor"] = "low"
    izin.geri_al()

    at = AgyTransport()
    a_biten = []
    a_parca = []
    a_oturum = []
    a_acilis = []
    a_giden = []
    a_oldur = []
    at.tur_bitti.connect(a_biten.append)
    at.metin_parcasi.connect(a_parca.append)
    at.oturum_hazir.connect(a_oturum.append)
    at._proc.baslat = lambda exe, argv, cwd: a_acilis.append((exe, list(argv), cwd))
    at._proc.girdi_yaz = lambda s: a_giden.append(json.loads(s))
    at._proc.oldur = lambda: a_oldur.append(True)
    _calisiyor = [False]
    at._proc.calisiyor_mu = lambda: _calisiyor[0]

    # Consent gate
    at.tur_gonder("merhaba")
    kontrol("agy izinsiz turu reddediyor",
            len(a_biten) == 1 and a_biten[0].hata_mi
            and a_biten[0].aciklama == izin.REDDEDILDI and not a_acilis)

    # Turn 1 with image attachment (must remain text-only!)
    a_biten.clear()
    izin.ver()
    at.tur_gonder("ilk mesaj", gorsel=b"\x89PNGfake")
    _calisiyor[0] = True
    kontrol("agy tur 1 baslatildi", len(a_acilis) == 1)
    a_argv1 = a_acilis[0][1]
    kontrol("agy stream-json ve guvenlik bayraklari var",
            "--input-format" in a_argv1 and "--output-format" in a_argv1
            and "--disable-slash-commands" in a_argv1
            and a_argv1[a_argv1.index("--model") + 1] == "gemini-4-hydrogen"
            and a_argv1[a_argv1.index("--effort") + 1] == "low", a_argv1)
    settings_arg = json.loads(a_argv1[a_argv1.index("--settings") + 1])
    kontrol("agy strict + tum deny kurallari var",
            settings_arg == AGY_AYARLAR, settings_arg)
    msg1 = a_giden[0]
    kontrol("agy tel bicimi sadece metin (image blogu yok)",
            msg1.get("event") == "user"
            and isinstance(msg1["message"]["content"], str)
            and "<system_instructions>" in msg1["message"]["content"]
            and "supports text only" in msg1["message"]["content"])

    at._satir_geldi(json.dumps({
        "event": "init", "conversation_id": "conv-999",
        "init": {"model": "gemini-4-hydrogen"},
    }))
    at._satir_geldi(json.dumps({
        "event": "step_update",
        "step_update": {"step_type": "user_input", "state": "DONE"},
    }))
    at._satir_geldi(json.dumps({
        "event": "step_update",
        "step_update": {"step_type": "agent_response", "state": "ACTIVE", "text_delta": "SEL"},
    }))
    at._satir_geldi(json.dumps({
        "event": "step_update",
        "step_update": {
            "step_type": "agent_response", "state": "DONE", "text_delta": "AM",
            "usage": {"input_tokens": 1000, "output_tokens": 10,
                      "cache_read_tokens": 200, "thinking_tokens": 5},
        },
    }))
    at._satir_geldi(json.dumps({
        "event": "result",
        "result": {
            "conversation_id": "conv-999", "status": "SUCCESS",
            "response": "SELAM", "duration_seconds": 1.2,
            "usage": {"input_tokens": 1000, "output_tokens": 10,
                      "cache_read_tokens": 200, "total_tokens": 1010},
        },
    }))
    kontrol("agy oturum_hazir yayildi",
            len(a_oturum) == 1 and a_oturum[0].endswith("-agy-conv-999"), a_oturum)
    kontrol("agy parcalar birikti", "".join(a_parca) == "SELAM", a_parca)
    kontrol("agy tur 1 tokenlari dogru",
            len(a_biten) == 1 and not a_biten[0].hata_mi
            and a_biten[0].tk_girdi == 1000 and a_biten[0].tk_cikti == 10
            and a_biten[0].tk_onbellek_okuma == 200 and a_biten[0].tk_baglam == 1200)

    # Turn 2: same process, no repeated system_instructions, cumulative result.usage ignored!
    a_biten.clear()
    at.tur_gonder("ikinci mesaj")
    kontrol("agy tur 2 ayni sureci kullaniyor", len(a_acilis) == 1)
    kontrol("agy tur 2 brief tekrar gondermiyor",
            "<system_instructions>" not in a_giden[1]["message"]["content"])
    # Change effort mid-turn -> deferred restart
    kontrol("agy tur ortasinda ayar degisimi erteleniyor",
            at.ayarlar_degisti() is False and at._yeniden_baslat_gerek is True)
    at._satir_geldi(json.dumps({
        "event": "step_update",
        "step_update": {
            "step_type": "agent_response", "state": "DONE", "text_delta": "TAMAM",
            "usage": {"input_tokens": 300, "output_tokens": 7,
                      "cache_read_tokens": 900, "thinking_tokens": 0},
        },
    }))
    at._satir_geldi(json.dumps({
        "event": "result",
        "result": {
            "conversation_id": "conv-999", "status": "SUCCESS",
            "response": "TAMAM", "duration_seconds": 99.0,
            "usage": {"input_tokens": 1300, "output_tokens": 17,
                      "cache_read_tokens": 1100, "total_tokens": 1317},
        },
    }))
    kontrol("agy tur 2 KUMULATIF result.usage yerine tur tokenlarini aliyor",
            a_biten[0].tk_girdi == 300 and a_biten[0].tk_cikti == 7
            and a_biten[0].tk_onbellek_okuma == 900 and a_biten[0].tk_baglam == 1200)
    kontrol("agy ertelenen yeniden baslatma tur sonunda yapildi",
            bool(a_oldur) and at._yeniden_baslat_gerek is False)

    # Restarted process should pass --conversation conv-999
    _calisiyor[0] = False
    _depo["Model"] = "agy:gemini-4-carbon"
    a_biten.clear()
    at.tur_gonder("ucuncu mesaj")
    a_argv3 = a_acilis[1][1]
    kontrol("agy yeniden baslarken --conversation ile surduruyor",
            "--conversation" in a_argv3 and "conv-999" in a_argv3
            and a_argv3[a_argv3.index("--model") + 1] == "gemini-4-carbon", a_argv3)
    at._satir_geldi(json.dumps({
        "event": "result",
        "result": {"conversation_id": "conv-999", "status": "ERROR", "error": "quota"},
    }))
    kontrol("agy ERROR status hata olarak donuyor",
            a_biten[0].hata_mi and a_biten[0].aciklama == "quota")

    # ------------------------------------------------------------ 6. Log & History & Controller
    bolum("6) SohbetGunlugu, kayitlar ve ConversationController")
    tmp_log = Path(tempfile.mkdtemp(prefix="kedicad_log_ha_"))
    g = SohbetGunlugu(tmp_log)
    g.oturum_ac("11111111-hermes-")
    g.kullanici("ilk")
    g.oturum_guncelle("11111111-hermes-local-xyz")
    kontrol("SohbetGunlugu hermes oturum id guncellendi",
            "session : 11111111-hermes-local-xyz" in g.dosya.read_text(encoding="utf-8"))
    g2 = SohbetGunlugu(tmp_log)
    g2.oturum_ac("22222222-agy-")
    g2.kullanici("ilk")
    g2.oturum_guncelle("22222222-agy-conv-abc")
    kontrol("SohbetGunlugu agy oturum id guncellendi",
            "session : 22222222-agy-conv-abc" in g2.dosya.read_text(encoding="utf-8"))

    kontrol("kayitlar.saglayici_belirle dort saglayiciyi ayiriyor",
            kayitlar.saglayici_belirle("a-codex-1") == "codex"
            and kayitlar.saglayici_belirle("a-hermes-local-1") == "hermes"
            and kayitlar.saglayici_belirle("a-agy-conv-1") == "antigravity"
            and kayitlar.saglayici_belirle("uuid-plain") == "claude")
    kontrol("yarim hermes ve agy oturumlari surdurulemez",
            not kayitlar.Kayit(Path("x"), "a-hermes-", "", "", "", 0, 0).surdurulebilir
            and not kayitlar.Kayit(Path("x"), "a-agy-", "", "", "", 0, 0).surdurulebilir
            and kayitlar.Kayit(Path("x"), "a-hermes-local-1", "", "", "", 0, 0).surdurulebilir
            and kayitlar.Kayit(Path("x"), "a-agy-conv-1", "", "", "", 0, 0).surdurulebilir)

    _depo["Model"] = "hermes"
    ctl = ConversationController()
    kontrol("controller HermesTransport olusturdu", isinstance(ctl.transport, HermesTransport))
    st_txt, st_tip = ctl._status_line(
        TurSonucu(model="hermes", tk_girdi=500, tk_cikti=50, sure_ms=1000), 1)
    kontrol("hermes status line ve tooltip dogru",
            "Hermes Agent CLI" in st_tip and "500 context" in st_txt
            and "1M" not in st_txt, (st_txt, st_tip))
    ctl_msj = []
    ctl.mesaj.connect(lambda r, m: ctl_msj.append((r, m)))
    ctl._watch_context(TurSonucu(tk_son_istem=300_000))
    kontrol("hermes icin Claude 250k uyarisi CIKMIYOR", not ctl_msj, ctl_msj)

    _depo["Model"] = "agy:gemini-4-neon"
    ctl.saglayici_degisti()
    kontrol("controller AgyTransport'a gecti", isinstance(ctl.transport, AgyTransport))
    st_txt, st_tip = ctl._status_line(
        TurSonucu(model="gemini-4-neon", tk_girdi=1200, tk_cikti=20, sure_ms=1000), 0)
    kontrol("agy status line ve tooltip dogru",
            "Antigravity CLI" in st_tip and "1.2k context" in st_txt
            and "1M" not in st_txt, (st_txt, st_tip))
    ctl_msj.clear()
    ctl._watch_context(TurSonucu(tk_son_istem=300_000))
    kontrol("agy icin Claude 250k uyarisi CIKMIYOR", not ctl_msj, ctl_msj)
    ctl._watch_context(TurSonucu(tk_son_istem=100_000))
    kontrol("agy compaction mesaji Antigravity adini kullaniyor",
            any("Antigravity summarised" in m for _, m in ctl_msj), ctl_msj)
    ctl.transport.kapat()

    # ------------------------------------------------------------ 7. Panel UI
    bolum("7) Panel UI — secici, genislik, gecmisten gecis")
    _depo["Model"] = "opus"
    panel = _dock.KediCADPanel()
    panel.resize(592, 800)
    panel.show()
    app.processEvents()
    asgari = panel.minimumSizeHint().width()
    kontrol("yeni modellerle panel asgari genisligi <= 592 px",
            asgari <= 592, asgari)
    kontrol("model secicide 8 oge var",
            panel.model_secici.count() == len(config.MODELLER),
            panel.model_secici.count())
    kontrol("Claude seciliyken Hermes model satiri GIZLI",
            panel.hermes_satiri.isHidden())

    # Switch to Hermes in the panel -> Hermes model bar appears & stays narrow
    h_idx = panel.model_secici.findData("hermes")
    panel.model_secici.setCurrentIndex(h_idx)
    app.processEvents()
    kontrol("Hermes secilince Hermes model satiri GORUNUR",
            not panel.hermes_satiri.isHidden())
    kontrol("Hermes satiri acikken de panel asgari genisligi <= 592 px",
            panel.minimumSizeHint().width() <= 592,
            panel.minimumSizeHint().width())
    kontrol("Hermes secicide Custom secenegi var",
            any(panel.hermes_model_secici.itemData(i) == panel._HERMES_OZEL
                for i in range(panel.hermes_model_secici.count())))
    # Pick a non-default Hermes model before any turn -> saves setting, keeps chat
    if panel.hermes_model_secici.count() > 2:
        onceki_oturum = panel.ctl.transport.oturum
        panel.hermes_model_secici.setCurrentIndex(1)
        secilen = panel.hermes_model_secici.itemData(1)
        kontrol("Hermes model secimi kaydediliyor",
                (config.hermes_model(), config.hermes_provider()) == secilen,
                (config.hermes_model(), config.hermes_provider(), secilen))
        kontrol("tur baslamadan degisim mevcut oturumu sifirlamiyor",
                panel.ctl.transport.oturum == onceki_oturum)
        # Simulate an active Hermes session -> changing model starts a fresh chat
        panel.ctl.transport._hermes_session = "local-started"
        panel.hermes_model_secici.setCurrentIndex(0)
        kontrol("oturum basladiktan sonra Hermes model degisimi yeni sohbet aciyor",
                panel.ctl.transport.oturum != onceki_oturum
                and not panel.ctl.transport._hermes_session)
    # Switch back to Opus -> Hermes bar hides again
    panel.model_secici.setCurrentIndex(0)
    app.processEvents()
    kontrol("Opus'a donunce Hermes satiri tekrar gizleniyor",
            panel.hermes_satiri.isHidden())

    # Resume switches provider to hermes and agy properly
    k_h = kayitlar.Kayit(tmp_log / "h.txt", "11111111-hermes-local-xyz",
                         "hermes", "2026-12-28T00:00", "test", 10, 1)
    panel._sohbeti_surdur(k_h)
    kontrol("gecmisten hermes sohbetine gecis",
            isinstance(panel.ctl.transport, HermesTransport)
            and panel.model_secici.currentData() == "hermes")
    k_a = kayitlar.Kayit(tmp_log / "a.txt", "22222222-agy-conv-abc",
                         "gemini-4-carbon", "2026-12-28T00:00", "test", 10, 1)
    panel._sohbeti_surdur(k_a)
    kontrol("gecmisten agy sohbetine gecis (dogru model)",
            isinstance(panel.ctl.transport, AgyTransport)
            and panel.model_secici.currentData() == "agy:gemini-4-carbon")

    panel.close()

except Exception:
    kontrol("beklenmeyen hata", False, traceback.format_exc())
finally:
    config.metin, config.yaz, locate.hermes_exe, locate.agy_exe = _asil

_yaz("")
_yaz("=" * 70)
_yaz("GECTI %d   BASARISIZ %d" % (gecti, basarisiz))
_yaz("=" * 70)
if basarisiz:
    sys.exit(1)
