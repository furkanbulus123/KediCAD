"""Turn-sending interface and the one-shot (process-per-turn) implementation.

The output format is `stream-json`: the reply can be shown WHILE it streams.
The earlier `json` format delivered everything in one piece at the end, and
the panel said "thinking" and stayed silent until the reply arrived - that
was the user's first complaint.

The stream schema was NOT GUESSED, it was derived by measuring real output
(see tests/test_akis_bicimi.py). Observed line types:

    system / subtype=init      the session id is here
    system / subtype=status    status="requesting" — the request is on its way
    system / subtype=compact_boundary
                               the CLI SUMMARISED the conversation to free
                               context (auto when the window fills, ~390K
                               tokens on Opus 5.5 — measured in the heykel
                               session 2026-12-16). compact_metadata:
                               trigger, pre_tokens, post_tokens. Field names
                               read from the CLI binary; the event itself is
                               in the session transcript.
    system / subtype=status status="compacting"
                               the summary is being written (took 46 s)
    system / subtype=thinking_tokens
                               HEARTBEAT. estimated_tokens (cumulative) +
                               estimated_tokens_delta. Arrives every ~1.5 s
                               while the model is thinking. THIS IS THE ONLY
                               REAL PROGRESS SIGNAL WE HAVE — because the
                               thinking_delta.thinking FIELD ARRIVES EMPTY
                               (the thinking text is redacted, measured). That
                               is why the panel used to say "thinking" and
                               then go quiet.
    stream_event               a wrapped Anthropic event:
       message_start             -> message.model  (which model is answering)
       content_block_start       -> content_block.type: "thinking" | "text"
       content_block_delta       -> delta.type: "thinking_delta" (field: thinking)
                                                "text_delta"     (field: text)
                                                "signature_delta" (ignored)
       content_block_stop / message_delta / message_stop
    assistant                  the completed message (fallback if the parts
                               were closed)
    rate_limit_event           status of the five-hour window
    result                     the SINGLE terminator: result, is_error,
                               session_id, total_cost_usd, duration_ms,
                               modelUsage

RULE: NEVER blow up on an unknown `type` value. New types can be added
(`rate_limit_event` showed up that way).

WE do not keep the conversation's continuity - the CLI's own session does.

PERSISTENT PROCESS (M6). A new claude.exe used to be started for every turn,
and the user rightly asked: "every message says 'connecting', can't it just
connect once?" Measured, it can, and it makes a big difference:

    turn 1 (cold start)      8.5 s
    turn 2 (same process)    2.4 s

As long as the process stays up, the startup cost is paid once. For that the
input format also became `--input-format stream-json`: stdin stays open and
each turn writes one user message as ONE LINE; stdin is never closed.

The same change also made VISUAL VERIFICATION possible. With `--tools ""` the
model has no file access, so it cannot read a screenshot; but an `image`
content block can be sent over stream-json input. MEASURED: the model
correctly described a test image sent as a base64 PNG block (3 black squares,
left half red). So the 3D view can be shown without loosening the security
boundary.
"""

from __future__ import annotations

import base64
import json
import re
import uuid
from dataclasses import dataclass, field

from PySide import QtCore

from .. import config, izin, locate, log
from .process import ClaudeProcess


def resim_turu(veri: bytes) -> str:
    """Views are PNG; an attached photo is a JPEG (see ekler.goruntuden)."""
    return "image/jpeg" if veri[:2] == b"\xff\xd8" else "image/png"


def _brief_yolu():
    """The whole system prompt: rules + FreeCAD API (workspace/CLAUDE.md).

    ONE file on purpose. The rules used to be a second, 27k-character string
    here, passed on the command line next to the file: it repeated the file,
    and Windows' ~32k command-line limit left no room to add anything. Why
    each rule is there: docs/prompt-notes.md.

    It used to be picked up automatically because claude.exe runs in
    workspace/. CLAUDE.md auto-discovery is now OFF (it also pulled in the
    user's private global CLAUDE.md), so the file is passed by path.
    """
    return config.calisma_dizini() / "CLAUDE.md"


# What the CLI says -> what the user can do about it. `/login` is a command of
# the terminal program; typed into the panel it does nothing.
_GIRIS_YOK = "Claude Code is not signed in."
_HATA_YARDIMI = (
    (re.compile(r"not logged in|/login|oauth token|invalid api key"
                r"|authentication_error|invalid authentication", re.I),
     _GIRIS_YOK + " Open a terminal, run  claude , sign in there, then send "
     "your message again."),
    (re.compile(r"no conversation found", re.I),
     "Claude Code no longer has this chat on this computer, so it cannot be "
     "continued. Press New chat and describe what you need; your document is "
     "not affected."),
    (re.compile(r"connection error|unable to connect|econnre|enotfound"
                r"|etimedout|fetch failed|network error", re.I),
     "Could not reach Anthropic. Check your internet connection (or proxy) "
     "and send your message again."),
)


def _hata_metni(nesne: dict, metin: str) -> str:
    """Why the turn failed, in words the user can act on.

    The reason is in `result` for some failures and only in `errors` for
    others (measured: a chat the CLI cannot find); reading `result` alone
    showed "unknown error". The CLI's own words always stay visible.
    """
    hatalar = nesne.get("errors") or []
    if not isinstance(hatalar, list):
        hatalar = [hatalar]
    ham = (metin or "\n".join(
        str(h.get("message") or h) if isinstance(h, dict) else str(h)
        for h in hatalar)).strip()
    if not ham:
        tur = str(nesne.get("subtype") or "").replace("_", " ")
        return (f"Claude Code stopped without giving a reason ({tur})." if tur
                else "Claude Code stopped without giving a reason.")
    for desen, yardim in _HATA_YARDIMI:
        if desen.search(ham):
            return f"{yardim}\n({ham})"
    return ham


@dataclass
class TurSonucu:
    oturum: str = ""
    hata_mi: bool = False
    metin: str = ""
    model: str = ""               # which model actually answered
    sure_ms: int = 0
    aciklama: str = ""            # human-readable reason if there was an error
    ham: dict = field(default_factory=dict)

    # The CLI returns total_cost_usd on every reply. CAREFUL: this is what
    # the job WOULD COST at API prices. When running on a subscription
    # (OAuth) there is NO such charge. Showing dollars in the panel misled
    # the user into thinking "I'm spending money"; TOKENS are shown instead
    # now, and the dollar equivalent only stays in the tooltip.
    maliyet_usd: float = 0.0

    # The CLI compacted the conversation during this turn:
    # {"tetik": "auto"|"manual", "once": pre_tokens, "sonra": post_tokens}.
    # None when it did not. WHY it is carried: the compaction used to be
    # invisible — the heykel session lost 383K tokens of history at 11:11,
    # waited 46 s, and neither the log nor the panel said a word.
    ozetleme: dict | None = None

    # Token breakdown (from result.usage). It has to be split in four
    # because these are not the same thing: tokens READ from the cache are
    # very cheap, tokens WRITTEN to the cache are expensive.
    tk_girdi: int = 0
    tk_cikti: int = 0
    tk_onbellek_okuma: int = 0
    tk_onbellek_yazma: int = 0

    @property
    def tk_toplam(self) -> int:
        return (self.tk_girdi + self.tk_cikti
                + self.tk_onbellek_okuma + self.tk_onbellek_yazma)

    # How many API calls were made this turn (number of `message_start`
    # events) and the prompt size of the LAST call. Both exist so the
    # context counter is correct.
    api_cagrisi: int = 0
    tk_son_istem: int = 0

    @property
    def tk_baglam(self) -> int:
        """The context SENT to the model this turn (context window fill).

        Leaves the output out: output goes to the reply, not the context.
        It grows as the chat gets longer - in a real session it was measured
        going from 7.3k to 57.9k (LOG/2026-08-19_dcd21af7.txt).

        CAREFUL — SPEND AND CONTEXT ARE NOT THE SAME THING. `result.usage`
        sums the WHOLE TURN; if a turn makes more than one API call the same
        context is counted twice. Measured (LOG/2026-08-21_df4ac3ea.txt):
        context jumped 86953 -> 179116 -> 92600, i.e. one turn showed ~2x,
        and that number was written to the user in the panel.

        The correct value is the prompt size of the LAST `message_start`:
        the context window is the size of a single request, not the turn's
        total. If that value is missing (old CLI, missing field) we fall
        back to the total — wrong, but better than NO number at all.
        """
        if self.tk_son_istem > 0:
            return self.tk_son_istem
        return self.tk_girdi + self.tk_onbellek_okuma + self.tk_onbellek_yazma


def _ozetleme_bilgisi(m: dict) -> dict:
    """compact_boundary line -> {"tetik", "once", "sonra"}. NEVER raises.

    Both spellings are read: the stream uses snake_case (`compact_metadata`,
    `pre_tokens`), the transcript file camelCase (`compactMetadata`,
    `preTokens`). A missing number stays 0 — the event alone is the news.
    """
    md = m.get("compact_metadata") or m.get("compactMetadata") or {}
    if not isinstance(md, dict):
        md = {}

    def _n(*adlar) -> int:
        for ad in adlar:
            try:
                v = int(md.get(ad) or 0)
            except Exception:
                v = 0
            if v:
                return v
        return 0

    return {"tetik": str(md.get("trigger") or "auto"),
            "once": _n("pre_tokens", "preTokens"),
            "sonra": _n("post_tokens", "postTokens")}


class ClaudeTransport(QtCore.QObject):
    """Common interface - the persistent-process version from M6 implements it with the same signals."""

    tur_basladi = QtCore.Signal()
    asama = QtCore.Signal(str)              # baglaniyor | dusunuyor | yaziyor
    dusunce_parcasi = QtCore.Signal(str)    # the model's thinking text, if any
    dusunce_olcusu = QtCore.Signal(int)     # estimated thinking tokens (cumulative)
    metin_parcasi = QtCore.Signal(str)      # reply text, while streaming
    limit_bilgisi = QtCore.Signal(str)      # usage window status
    tur_bitti = QtCore.Signal(object)       # TurSonucu
    durum_degisti = QtCore.Signal(str)      # bosta | calisiyor | oluyor

    def tur_gonder(self, istem: str) -> None:
        raise NotImplementedError

    def iptal(self) -> None:
        raise NotImplementedError

    def mesgul_mu(self) -> bool:
        raise NotImplementedError

    def ayarlar_degisti(self) -> bool:
        """A setting that affects the process arguments changed. Returns: applied."""
        return True


class KaliciTransport(ClaudeTransport):
    """KEEPS a single claude.exe process UP across turns.

    The process starts on the first turn and stdin stays open; later turns
    write one more line to the same process. Measured: turn 1 = 8.5 s,
    turn 2 = 2.4 s.

    If the process dies (crash, cancel, timeout), the next turn restarts it
    and continues the chat where it left off with `--resume <session>` - the
    user loses no context.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._oturum = str(uuid.uuid4())
        self._ilk_tur = True
        self._proc = ClaudeProcess(self)
        self._mesgul = False

        self._sonuc_nesnesi: dict | None = None
        self._metin_parcalari: list[str] = []
        self._model = ""
        self._son_satirlar: list[str] = []   # last N lines, for debugging
        self._zaman_asti = False
        self._api_cagrisi = 0
        self._tk_son_istem = 0
        self._ozetleme: dict | None = None
        self._yeniden_baslat_gerek = False

        self._proc.satir.connect(self._satir_geldi)
        self._proc.bitti.connect(self._bitti)
        self._proc.baslatilamadi.connect(self._baslatilamadi)

        # SILENCE clock. Reset on every stdout line, so what is measured is
        # not "total time" but "when did it last make a sound". A clock that
        # looked at total time would kill a turn that thinks long but is
        # working fine.
        self._saat = QtCore.QTimer(self)
        self._saat.setSingleShot(True)
        self._saat.timeout.connect(self._zaman_asimi)

    # -- public ------------------------------------------------------------

    def mesgul_mu(self) -> bool:
        return self._mesgul

    def ayarlar_degisti(self) -> bool:
        """Model or effort changed: kill the idle process. Returns: applied.

        WHY IT IS NEEDED. `--model` and `--effort` are given when the
        process STARTS, and the process stays up across turns (the whole
        reason this class exists: turn 1 = 8.5 s, turn 2 = 2.4 s). So
        changing the model mid-session USED TO DO NOTHING — the box's hint
        said "applies from the next message" and that was not true.

        Killing it is safe and LOSES NO CONTEXT: when the idle process dies
        the next turn starts a new one with `--resume <session>` (see
        `_bitti`). The only cost is the restart (~6 s).

        We do NOT touch it MID-TURN: cutting off a streaming reply costs
        more than applying the setting one turn late. In that case it
        returns False and the caller tells the user the truth.
        """
        if self._mesgul:
            # We don't forget: it will be killed when the turn ends (see
            # _turu_bitir). Otherwise the setting would be saved but NEVER
            # applied — the very bug we are fixing, one step later.
            self._yeniden_baslat_gerek = True
            return False
        if self._proc.calisiyor_mu():
            self._proc.oldur()
        return True

    @property
    def oturum(self) -> str:
        return self._oturum

    def yeni_oturum(self) -> None:
        """Resets the chat - the next turn starts with a clean context."""
        self._oturum = str(uuid.uuid4())
        self._ilk_tur = True
        # The old process carries the old session; close it so the next
        # turn starts clean.
        self._proc.oldur()

    def oturumu_surdur(self, oturum: str) -> None:
        """Attaches to an old session - the next turn becomes `--resume <session>`.

        Why no context is lost: we do not carry the history, the CLI loads
        it from its own session file. So the only job left is to give the
        right id and kill the idle process - that process carries the OLD
        session.

        `_ilk_tur = False` is critical: if it stayed True, `--session-id`
        would go into the arguments and the CLI would refuse it with "this
        id already exists".
        """
        if not oturum:
            return
        self._oturum = oturum
        self._ilk_tur = False
        self._proc.oldur()

    def kapat(self) -> None:
        """Called when FreeCAD closes - let's not leave a process behind."""
        self._proc.oldur()

    def tur_gonder(self, istem: str,
                   gorsel: "bytes | list[bytes] | None" = None) -> None:
        """If `gorsel` is given, the image is added as a base64 `image` block.

        If a list is given, each frame becomes a separate `image` block —
        that is how the multi-angle visual check is sent, no need to merge
        the images.

        The model has no file access (`--tools ""`), so it cannot read a
        screenshot - a content block is the only way to get the image to
        it. MEASURED: the model correctly described a test image sent this
        way.
        """
        if self._mesgul:
            raise RuntimeError("the previous turn is still running")

        # NO CONSENT, NO REQUEST. The panel asks first (dock.gonder); this is
        # the second door, and the one that cannot be forgotten: every turn,
        # automatic ones included, comes through here (see izin.py).
        if config.codex_mi() or not izin.verildi_mi():
            self.tur_basladi.emit()
            self._mesgul = True
            self._turu_iptal_et(izin.REDDEDILDI)
            return

        self._sonuc_nesnesi = None
        self._metin_parcalari = []
        self._model = ""
        self._son_satirlar = []
        self._zaman_asti = False
        self._api_cagrisi = 0
        self._tk_son_istem = 0
        self._ozetleme = None
        self._mesgul = True

        self.durum_degisti.emit("calisiyor")
        self.tur_basladi.emit()

        # IF THE PROCESS IS ALREADY UP we do not restart it - that was
        # exactly the user's question ("do we have to connect on every
        # message"). The startup cost is paid only on the first turn.
        try:
            if not self._proc.calisiyor_mu():
                self.asama.emit("baglaniyor")
                exe = locate.claude_exe()
                self._proc.baslat(str(exe), self._argv(),
                                  str(config.calisma_dizini()))
                if not self._mesgul:
                    return          # did not start; already reported
            else:
                self.asama.emit("istek gonderildi")

            # stdin STAYS OPEN. The prompt goes over stdin, not the command
            # line: once the document context grows to kilobytes, Windows'
            # ~32k argument limit and quote escaping become a problem;
            # stdin has no such limit.
            icerik: list[dict] = []
            # It can be a single frame or several angles (see gorunum.
            # yakala_cok). Image(s) BEFORE THE TEXT: the model should first
            # see what it is looking at, then read what is asked.
            kareler = gorsel if isinstance(gorsel, (list, tuple)) else (
                [gorsel] if gorsel else [])
            for kare in kareler:
                icerik.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": resim_turu(kare),
                               "data": base64.b64encode(kare).decode("ascii")},
                })
            icerik.append({"type": "text", "text": istem})

            self._proc.girdi_yaz(json.dumps({
                "type": "user",
                "message": {"role": "user", "content": icerik},
            }, ensure_ascii=False) + "\n")
        except locate.BulunamadiHatasi as e:
            self._turu_iptal_et(str(e))
            return
        except Exception as e:
            self._turu_iptal_et(f"could not send request: {e}")
            return

        self._saat.start(config.zaman_asimi() * 1000)

    def _baslatilamadi(self, mesaj: str) -> None:
        """The program could not be started, so `_bitti` will never come.

        Without this the panel stayed busy for ever: Cancel and the clock
        only kill a process, and there was none.
        """
        if self._mesgul:
            self._turu_iptal_et(f"could not start Claude Code: {mesaj}\n"
                                f"Check that  claude --version  works in a "
                                f"terminal, then send your message again.")

    def _turu_iptal_et(self, aciklama: str) -> None:
        self._saat.stop()
        self._mesgul = False
        self.durum_degisti.emit("bosta")
        self.tur_bitti.emit(TurSonucu(hata_mi=True, aciklama=aciklama))

    def iptal(self) -> None:
        if not self._mesgul:
            return
        self.durum_degisti.emit("oluyor")
        self._saat.stop()
        # In the persistent process, cancel kills the process too - there is
        # no other way to cut off a streaming reply. The next turn continues
        # with --resume.
        self._proc.oldur()

    # -- arguments ---------------------------------------------------------

    def _argv(self) -> list[str]:
        a = [
            "-p",
            # INPUT is stream-json too: stdin stays open and each turn writes
            # one line. A precondition for the persistent process and (later)
            # for sending images.
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            # --verbose is REQUIRED when stream-json is used with -p; without
            # it the CLI rejects the command.
            "--verbose",
            "--include-partial-messages",
            "--model", config.model(),
            # The AI has no file access OF ITS OWN. This is a stronger
            # guarantee than any AST scan: the only thing that touches the
            # disk is code the user pressed Run on in the panel.
            "--tools", "",
            "--permission-mode", "dontAsk",
            # NOTHING OF THE USER'S OWN SETUP COMES IN. Measured with this
            # very CLI (2.1.319): without these flags a KediCAD session also
            # loaded the user's claude.ai connectors (Gmail, Drive, Calendar
            # ...) as MCP servers, and their global ~/.claude/CLAUDE.md went
            # to the model with every request. Their allow rules or hooks
            # could likewise widen what the model may do. --bare would cut
            # all of it but does not read the subscription login, so:
            #   --strict-mcp-config      no MCP server at all (none is given)
            #   --setting-sources project only workspace/ settings (ours)
            #   CLAUDE_CODE_DISABLE_CLAUDE_MDS (process._ortam) no CLAUDE.md
            #   auto-discovery — so our own brief is passed explicitly:
            "--strict-mcp-config",
            "--setting-sources", "project",
            "--append-system-prompt-file", str(_brief_yolu()),
        ]
        # AMOUNT OF THINKING. 91-94% of the latency is thinking (measured, see
        # config.EFORLAR).
        a += ["--effort", config.efor()]

        if self._ilk_tur:
            a += ["--session-id", self._oturum]
        else:
            a += ["--resume", self._oturum]

        butce = config.butce_usd()
        if butce and butce > 0:
            a += ["--max-budget-usd", str(butce)]
        return a

    # -- stream parsing ----------------------------------------------------

    def _satir_geldi(self, s: str) -> None:
        # It made a sound -> restart the silence clock.
        if self._mesgul:
            self._saat.start(config.zaman_asimi() * 1000)
        self._son_satirlar = (self._son_satirlar + [s])[-40:]
        try:
            m = json.loads(s)
        except Exception:
            return                      # a noise line; don't break the stream
        if not isinstance(m, dict):
            return

        tip = m.get("type")

        if tip == "result":
            # IN THE PERSISTENT PROCESS THIS IS WHAT ENDS THE TURN, not the
            # process dying. In the one-shot version the turn closed in
            # `_bitti`; since the process now stays up, no such signal comes.
            self._sonuc_nesnesi = m
            self._turu_bitir(m)
        elif tip == "system":
            alt = m.get("subtype")
            if alt == "init" and m.get("session_id"):
                self._oturum = m["session_id"]
            elif alt == "thinking_tokens":
                # HEARTBEAT. Arrives while the model is thinking; the only
                # basis for the panel being able to say "still working".
                try:
                    self.dusunce_olcusu.emit(int(m.get("estimated_tokens") or 0))
                except Exception:
                    pass
                self.asama.emit("dusunuyor")
            elif alt == "status" and m.get("status") == "requesting":
                self.asama.emit("istek gonderildi")
            elif alt == "status" and m.get("status") == "compacting":
                self.asama.emit("baglam ozetleniyor")
            elif alt == "api_retry":
                # Up to 10 tries, minutes in all; it looked like thinking.
                neden = ("no connection" if m.get("error_status") is None
                         else f"server error {m['error_status']}")
                self.asama.emit(f"{neden}, retry {m.get('attempt', '?')}"
                                f"/{m.get('max_retries', '?')}")
            elif alt == "compact_boundary":
                self._ozetleme = _ozetleme_bilgisi(m)
        elif tip == "stream_event":
            self._olay(m.get("event") or {})
        elif tip == "rate_limit_event":
            self._limit(m.get("rate_limit_info") or {})
        # Unknown types are ignored ON PURPOSE: the CLI can add new types
        # (rate_limit_event showed up that way) and the panel must not die
        # from it.

    def _olay(self, ev: dict) -> None:
        et = ev.get("type")

        if et == "message_start":
            msj = ev.get("message") or {}
            self._model = msj.get("model") or self._model
            # SOURCE OF THE CONTEXT COUNTER. A turn can make more than one
            # API call; `result.usage` summed them all and showed the context
            # doubled (see TurSonucu.tk_baglam). The size of a single request
            # is here, and the last call is the chat's actual current size.
            self._api_cagrisi += 1
            kul = msj.get("usage") or {}

            def _t(ad: str) -> int:
                try:
                    return int(kul.get(ad) or 0)
                except Exception:
                    return 0

            istem = (_t("input_tokens") + _t("cache_read_input_tokens")
                     + _t("cache_creation_input_tokens"))
            if istem:
                self._tk_son_istem = istem

        elif et == "content_block_start":
            tur = ((ev.get("content_block") or {}).get("type"))
            self.asama.emit("dusunuyor" if tur == "thinking" else "yaziyor")

        elif et == "content_block_delta":
            d = ev.get("delta") or {}
            dt = d.get("type")
            if dt == "text_delta":
                parca = d.get("text") or ""
                if parca:
                    self._metin_parcalari.append(parca)
                    self.metin_parcasi.emit(parca)
            elif dt == "thinking_delta":
                # Usually arrives empty (the thinking text is not exposed);
                # when it does arrive filled, we want to show it to the user.
                parca = d.get("thinking") or ""
                if parca:
                    self.dusunce_parcasi.emit(parca)
            # signature_delta: a cryptographic signature, nothing to show

    def _limit(self, bilgi: dict) -> None:
        durum = bilgi.get("status")
        if durum and durum != "allowed":
            self.limit_bilgisi.emit(f"usage limit: {durum}")
        elif bilgi.get("isUsingOverage"):
            self.limit_bilgisi.emit("usage limit exceeded (overage)")

    # -- ending ------------------------------------------------------------

    def _zaman_asimi(self) -> None:
        sn = config.zaman_asimi()
        log.uyari(f"no output for {sn} s, closing the process")
        # A separate flag is required: oldur() sets the "deliberate kill"
        # mark, and without this it cannot be told apart from the user
        # pressing Cancel — the log said "cancelled" and the reason was
        # invisible.
        self._zaman_asti = True
        self._proc.oldur()

    def _bitti(self, kod: int, stderr_kuyruk: str) -> None:
        """The process DIED. In persistent mode this normally happens outside a turn."""
        self._saat.stop()

        if not self._mesgul:
            # An idle process dying is not a problem: the next turn starts a
            # new one with --resume and the chat continues where it left off.
            if kod != 0:
                log.uyari(f"the claude process exited while idle (code {kod})")
            return

        # It died MID-TURN: cancel, timeout or crash.
        self._mesgul = False
        if self._ilk_tur:
            # Nothing was answered yet. The CLI may already have written this
            # id down, and then refuses it for good: "Session ID ... is
            # already in use" on every message until New chat.
            self._oturum = str(uuid.uuid4())
        self.durum_degisti.emit("bosta")

        if self._zaman_asti:
            self.tur_bitti.emit(TurSonucu(
                hata_mi=True,
                aciklama=f"No output from claude for {config.zaman_asimi()} s; "
                         f"the process was closed. (This is not long "
                         f"thinking — it sends a heartbeat every second "
                         f"while thinking. Likely a network or process issue.)"))
            return

        if self._proc.kasitli_olduruldu_mu():
            self.tur_bitti.emit(TurSonucu(hata_mi=True, aciklama="cancelled"))
            return

        kuyruk = (stderr_kuyruk or "").strip()
        aciklama = f"the claude process exited unexpectedly (code {kod})"
        if kuyruk:
            aciklama += f"\n{kuyruk[-1500:]}"
        elif self._son_satirlar:
            aciklama += "\nlast lines:\n" + "\n".join(self._son_satirlar[-5:])
        self.tur_bitti.emit(TurSonucu(hata_mi=True, aciklama=aciklama))

    def _turu_bitir(self, nesne: dict) -> None:
        """The `result` line arrived - the turn is over, THE PROCESS STAYS UP."""
        self._saat.stop()
        self._mesgul = False
        self.durum_degisti.emit("bosta")

        # After the first successful turn, --resume is used if the process dies.
        self._oturum = nesne.get("session_id") or self._oturum
        self._ilk_tur = False

        # The model/effort was changed mid-turn: apply it NOW. If what we
        # deferred were forgotten, the setting would be saved and never take
        # effect.
        if self._yeniden_baslat_gerek:
            self._yeniden_baslat_gerek = False
            if self._proc.calisiyor_mu():
                self._proc.oldur()

        hata_mi = bool(nesne.get("is_error", False))

        # Text: the full text in the result line is authoritative; the
        # streamed parts were only for display. If the result is empty we
        # fall back to the parts.
        metin = str(nesne.get("result", "") or "") or "".join(self._metin_parcalari)

        # The model in message_start is the one that ACTUALLY ANSWERED.
        # modelUsage also includes helper models the CLI uses for its own
        # internal work (e.g. haiku for title generation) - writing those
        # too produced a confusing line like "claude-haiku-4-5,
        # claude-opus-5" in the panel. We use message_start first.
        model_adi = self._model
        if not model_adi:
            kullanim = nesne.get("modelUsage") or {}
            if isinstance(kullanim, dict) and kullanim:
                # The model that produced the most output is the one that answered.
                model_adi = max(
                    kullanim.items(),
                    key=lambda kv: (kv[1] or {}).get("outputTokens", 0))[0]

        aciklama = _hata_metni(nesne, metin) if hata_mi else ""
        if aciklama.startswith(_GIRIS_YOK) and self._proc.calisiyor_mu():
            self._proc.oldur()      # a new one will read the new sign-in

        kul = nesne.get("usage") or {}

        def _t(ad: str) -> int:
            try:
                return int(kul.get(ad, 0) or 0)
            except Exception:
                return 0

        self.tur_bitti.emit(TurSonucu(
            oturum=self._oturum,
            hata_mi=hata_mi,
            metin=metin,
            model=model_adi,
            maliyet_usd=float(nesne.get("total_cost_usd", 0.0) or 0.0),
            tk_girdi=_t("input_tokens"),
            tk_cikti=_t("output_tokens"),
            tk_onbellek_okuma=_t("cache_read_input_tokens"),
            tk_onbellek_yazma=_t("cache_creation_input_tokens"),
            api_cagrisi=self._api_cagrisi,
            tk_son_istem=self._tk_son_istem,
            ozetleme=self._ozetleme,
            sure_ms=int(nesne.get("duration_ms", 0) or 0),
            aciklama=aciklama,
            ham=nesne,
        ))
