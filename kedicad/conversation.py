"""Turn orchestration — the brain between the panel and the transport/execution layers.

The UI knows NOTHING (imports no widgets); it only emits signals. That way
the chat logic can be tested independently of the UI.
"""

from __future__ import annotations

import re
import time

from PySide import QtCore, QtGui

from . import arka_olcum, config, ekler as _ekler, gorunum, log
from .context import serializer
from .execution import blocks
from .execution.executor import CodeExecutor, kirp
from .sohbet_log import SohbetGunlugu
from .transport.transport import KaliciTransport, TurSonucu
from .transport.codex import CodexTransport


# The marker the model uses to ask for a visual. The contract says "END
# your reply with this marker"; the two accepted spots are this: on its own
# line, or at the very end of the message. The marker appearing in the
# middle of the text does not trigger, otherwise a sentence like "I don't
# need to do a visual check" would take a picture.
# Both spellings are accepted in case it gets typed with Turkish characters.
# A trailing "3" means the model wants THREE ANGLES (a big change).
#
# WHY THE LINE END IS ACCEPTED TOO: measured — the model wrote
# "...baskiya hazir — GORSEL-KONTROL", the marker was not on its own line,
# so the host SILENTLY sent nothing and the model could not learn that.
# 1 in 5 requests was lost this way, and 41 seconds later the user had to
# type it.
#
# The "YAKIN <name>" suffix: zooms the camera in on those objects (see
# gorunum.yakala_yakin). The rationale was measured — when the whole model
# fits the frame, a square gives ~4 px/mm and fine work is invisible
# (MANTIK 39). The names are the FreeCAD INTERNAL names, comma-separated;
# no spaces allowed in the pattern, so the rest of the sentence is not
# mistaken for a name.
_VISUAL_MARKER = re.compile(
    r"(?:^[ \t]*|[ \t—:-][ \t]*)G[OÖ]RSEL-KONTROL(?:[ \t]+(3))?"
    r"(?:[ \t]+YAKIN[ \t]+([A-Za-z0-9_]+(?:,[A-Za-z0-9_]+)*))?[ \t]*$",
    re.MULTILINE | re.IGNORECASE)

# At most this many objects in a close-up. Beyond that it stops being
# "close": the camera pulls back to fit everything in the frame and we are
# left with a general view again.
_CLOSEUP_MAX = 3

# Does the marker APPEAR in the text but not match the pattern above? Then
# we don't stay silent: a single sentence is appended to the next automatic
# prompt. It costs no extra turn, it rides on the prompt that is already
# going out.
_VISUAL_KEYWORD = re.compile(r"G[OÖ]RSEL-KONTROL", re.IGNORECASE)
_VISUAL_WARNING = ("Note: your reply contained GORSEL-KONTROL but not at "
                   "the END, so no image was sent. If you really want to "
                   "look, end your reply with that marker alone.")

# At most this many visual-check turns in a row. The model can look at a
# picture and ask for another one; on the third we stop and hand the ball
# to the user.
_VISUAL_LIMIT = 2

# Sent ONCE, with the first turn after Claude Code summarised the chat.
# Measured (heykel, 2026-12-16): right after the summary the model re-planned
# the tower joints the user had undone two minutes earlier, and three turns
# went by before they agreed again. A general reminder does not trigger
# (MANTIK 35.2); this names exactly what went wrong.
_COMPACTION_NOTE = (
    "<note>\nThe earlier part of this chat was summarised automatically to "
    "free context, so details of earlier turns may be missing. Before you "
    "redo, re-plan or re-propose anything from earlier, check undo_stack and "
    "the object list below — do not bring back work the user undid. If you "
    "are unsure what the user decided, ask in one short sentence.\n</note>")

# THE VISUAL SYSTEM IS OFF FOR NOW (user's decision, 2026-08-28).
#
# THE CODE WAS NOT DELETED, IT WAS DEACTIVATED — it can be fixed and
# switched back on later. To turn it on: set this to True and put the
# GORSEL-KONTROL clause back into workspace/CLAUDE.md (both are
# needed; if the prompt does not describe it, the model never writes
# the marker).
#
# WHY IT WAS TURNED OFF — an experiment was run (PLAN S9, same prompt
# three times):
#   A  with photo     6 blocks, 129 KB frame, 48.7k tokens -> good
#   B1 without photo  4 blocks,   0 KB,      37.2k tokens -> bad
#   B2 without photo  8 blocks,   0 KB,      50.6k tokens -> BEST
# The best and the worst run were in the SAME arm. So what separated
# quality was not the image but the STEP COUNT (4 -> bad, 6 -> good,
# 8 -> best), and the measured cost of the photo in this pair was +31%
# tokens, +44% time. The image's contribution is below measurement noise;
# not enough samples for a firm verdict, but the cost is certain and the
# benefit is not.
VISUAL_ENABLED = False

# The marker the model uses to undo its OWN change.
# The user's question: "can't the AI do the undoing too, why force it on
# the user?" It can — only what it undoes has to be checked.
_UNDO_MARKER = re.compile(r"^[ \t]*GER[İI]-AL[ \t]*$",
                          re.MULTILINE | re.IGNORECASE)

# At most this many automatic undos in a row. The model could undo and undo
# again; such a loop tears the user's work down turn by turn.
_UNDO_LIMIT = 2

# The prefix on operations opened by the executor. The ONLY thing that
# tells whether the top undo record was left by the AI or by the user.
_AI_PREFIX = "AI: "

# How many AUTOMATIC repair turns are requested when the code blows up.
# PLAN M4's budget. More than two turns into a long chain without the user
# knowing.
_REPAIR_LIMIT = 2

# FULL-AUTO: at most this many runs in a row without the user doing anything.
# Not a budget for a normal job (the best measured one took 8 blocks), only
# a stop for a chain that never ends while nobody is watching.
_AUTO_LIMIT = 50

# Rides on every turn while full-auto is on. The contract tells the model
# that the user presses Run on each card and reads it first; in this mode
# neither is true, and the difference has to be said.
_FULL_AUTO_NOTE = (
    "<mode>\nFULL-AUTO is on for this turn: the host runs your code block as "
    "soon as your reply ends. Nobody presses Run and nobody reads the code "
    "first. Work through your plan to the end on your own: one writing block "
    "per reply, read its result, fix what is wrong, then the next step.\n"
    "- Do not ask for approval and do not tell the user to press Run. When a "
    "sensible default exists, take it, say it in one line and go on.\n"
    "- Ask (without a code block) only when the job cannot be built without "
    "the answer, or before deleting or replacing something the user made "
    "that they did not clearly ask you to.\n"
    "- Stay inside the open document: no other files, programs or network "
    "unless the user asked for it (an export, for example).\n"
    "- When the job is finished, reply WITHOUT a code block. That is what "
    "ends the run.\n</mode>")


def _short_num(n: int) -> str:
    """12400 -> '12.4k'. The panel is cramped, raw numbers are unreadable."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


class ConversationController(QtCore.QObject):
    # role: "user" | "ai" | "sistem"
    mesaj = QtCore.Signal(str, str)          # role, text
    akis_basladi = QtCore.Signal()           # open the live reply box
    akis_parcasi = QtCore.Signal(str)        # reply text, as it streams
    dusunce_parcasi = QtCore.Signal(str)     # the model's thinking text (if any)
    dusunce_olcusu = QtCore.Signal(int)      # estimated thinking tokens
    akis_bitti = QtCore.Signal()
    asama = QtCore.Signal(str)               # idle | thinking | writing
    oneri = QtCore.Signal(object)            # blocks.KodBloku
    calisma_basliyor = QtCore.Signal(object)  # KodBloku, full-auto only
    calisma_sonucu = QtCore.Signal(object)   # executor.CalismaSonucu
    durum = QtCore.Signal(str)               # bosta | calisiyor | oluyor
    bilgi_satiri = QtCore.Signal(str, str)   # text, tooltip

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.executor = CodeExecutor()
        self.gunluk = SohbetGunlugu()

        # Tokens accumulated over the session — "how much did I spend in
        # this chat".
        self._tk_total = 0
        self._turn_count = 0
        self._streaming = False

        # Visual-check state. `_visual_pending`: the model asked for
        # GORSEL-KONTROL but the same reply also had code -> capture AFTER
        # the code has run.
        self._visual_pending = False
        self._visual_turns = 0
        # Did the model ask for THREE ANGLES this time ("GORSEL-KONTROL 3").
        self._visual_multi = False
        # "GORSEL-KONTROL YAKIN Name1,Name2" — objects to zoom the camera
        # in on.
        self._visual_closeup: list[str] = []
        # The marker appeared in the text but not at the end of the reply
        # -> a one-sentence note will be appended to the next AUTOMATIC
        # prompt.
        self._visual_warning = False
        # Objects ADDED by the last block that ran. The host grants the
        # three-frame allowance based on this (see _frame_count).
        self._last_added: list[str] = []
        self._undo_turns = 0
        self._repair_turns = 0
        self._last_error = ""

        # FULL-AUTO (the panel's button): code blocks run without the user
        # pressing Run. Never stored in the settings — every FreeCAD start
        # begins with it off.
        self.full_auto = False
        self._auto_timer = QtCore.QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(self._auto_step)
        self._turn_doc = ""        # document the last turn was about

        # The pairs the overlap checks had no time for. While they are
        # measured, the result they belong to waits here.
        self._arka = arka_olcum.ArkaOlcum(self)
        self._arka.bitti.connect(self._background_done)
        self._arka_is = None       # (block, result, kullanici_mi)

        # What the model has already seen of the object list (see
        # serializer.NesneHafizasi), and what the context did last turn.
        self._nesne_hafizasi = serializer.NesneHafizasi()
        self._context_reset()

        self._transport_kur()
        self.gunluk.oturum_ac(self.transport.oturum)

    def _transport_kur(self):
        if config.codex_mi():
            self.transport = CodexTransport(self)
            self.transport.oturum_hazir.connect(self.gunluk.codex_oturumu)
            self.transport.giris_gerekli.connect(self._codex_sign_in)
        else:
            self.transport = KaliciTransport(self)
        self.transport.tur_bitti.connect(self._turn_done)
        self.transport.durum_degisti.connect(self.durum.emit)
        self.transport.metin_parcasi.connect(self._text_chunk)
        self.transport.dusunce_parcasi.connect(self.dusunce_parcasi.emit)
        self.transport.dusunce_olcusu.connect(self.dusunce_olcusu.emit)
        self.transport.asama.connect(self.asama.emit)
        self.transport.limit_bilgisi.connect(
            lambda text: self.mesaj.emit("sistem", text))

    def _codex_sign_in(self, url: str) -> None:
        """Opens Codex's sign-in page. The address is not logged."""
        opened = url.startswith("https://") and \
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))
        self.gunluk.sistem("CODEX SIGN-IN page "
                           + ("opened" if opened else "could not be opened"))
        self.mesaj.emit("sistem", (
            "Codex needs you to sign in once for KediCAD. Finish it on the "
            "page that just opened in your browser; your message is sent "
            "right after." if opened else
            "Codex needs you to sign in once for KediCAD. Open this address "
            f"in your browser; your message is sent right after:\n{url}"))

    def saglayici_degisti(self):
        self.transport.kapat()
        self.transport.deleteLater()
        self._transport_kur()
        self.executor.namespace_temizle()
        self._tk_total = self._turn_count = 0
        self._visual_pending = self._visual_warning = self._visual_multi = False
        self._visual_turns = self._undo_turns = self._repair_turns = 0
        self._visual_closeup = []
        self._last_added = []
        self._last_error = ""
        self._context_reset()
        self.gunluk.oturum_ac(self.transport.oturum)
        self.bilgi_satiri.emit("", "")

    def _context_reset(self) -> None:
        """A different conversation starts: nothing of it is in the model yet."""
        self._nesne_hafizasi.sifirla()
        self._prev_context = 0
        self._compaction_note = False
        self._context_warned = False
        self._background_drop()
        self._auto_timer.stop()
        self._auto_runs = 0
        self._auto_wait_told = False
        # Blocks of the LAST reply that have not run yet.
        self._waiting: list[blocks.KodBloku] = []
        # Results of the other blocks of the same reply; they ride on the
        # next turn (only one automatic turn can go out at a time).
        self._earlier_results: list[str] = []

    # -- public -----------------------------------------------------------

    def mesgul_mu(self) -> bool:
        return self.transport.mesgul_mu() or self._arka_is is not None

    def gonder(self, metin: str, gorsel: bytes | None = None,
               kullanici_mi: bool = True, ekler=(), eksik=()) -> None:
        """`ekler`: what the user attached (ekler.Ek). `eksik`: file paths in
        the message that could not be attached — the model is told, so it
        does not talk about a file it never saw."""
        metin = (metin or "").strip()
        if not metin and ekler:
            metin = "See the attached files."
        if not metin:
            return
        if self.mesgul_mu():
            self.mesaj.emit("sistem", "The previous request is still running. "
                                      "Wait for it or press Cancel.")
            return

        # A new turn: the cards of the previous reply are no longer "next".
        self._auto_timer.stop()
        self._waiting = []

        # A REAL user message resets the visual-check counter; an
        # automatically sent visual turn does not reset it, otherwise the
        # limit would never be reached.
        if kullanici_mi:
            self._visual_turns = 0
            self._undo_turns = 0
            self._repair_turns = 0
            self._last_error = ""
            self._visual_warning = False
            self._auto_runs = 0
        elif self._visual_warning:
            # A dropped visual request does NOT stay silent. We open no
            # extra turn; it rides at the end of the automatic prompt that
            # is already going out.
            metin = metin + "\n\n" + _VISUAL_WARNING
            self._visual_warning = False

        if kullanici_mi:
            self.mesaj.emit("user", "\n".join(
                x for x in (metin, _ekler.kisa_ozet(ekler)) if x))
        self.gunluk.oturum_ac(self.transport.oturum)
        # A message the human typed and a turn the panel sent on its own
        # must be DISTINGUISHABLE in the log.
        (self.gunluk.kullanici if kullanici_mi else self.gunluk.otomatik)(
            "\n".join(x for x in (metin, _ekler.gunluk_ozeti(ekler)) if x))

        self.executor.oturumu_ayarla(self.transport.oturum)
        self._streaming = False
        self._t0 = time.time()
        self._turn_doc = self._doc_name()
        try:
            context = serializer.belge_metni(hafiza=self._nesne_hafizasi)
        except Exception as e:
            log.uyari(f"could not read the document context: {e}")
            context = "<document>unreadable</document>"
            self._nesne_hafizasi.sifirla()
        if self._compaction_note:
            self._compaction_note = False
            context = _COMPACTION_NOTE + "\n\n" + context
            self.gunluk.sistem("COMPACTION NOTE sent with this turn "
                               "(full object list)")
        if kullanici_mi:
            try:
                refs = serializer.isaret_metni(metin)
            except Exception as e:                           # noqa: BLE001
                log.uyari(f"could not read the @references: {e}")
                refs = ""
            if refs:
                context += "\n\n" + refs

        block = _ekler.istem_metni(ekler, eksik)
        if block:
            context += "\n\n" + block
        if self._earlier_results:
            context += ("\n\n<earlier_results>\nThe other code blocks of your "
                        "last reply:\n" + "\n---\n".join(self._earlier_results)
                        + "\n</earlier_results>")
            self._earlier_results = []
        if self.full_auto:
            context += "\n\n" + _FULL_AUTO_NOTE
        if ekler:
            gorsel = _ekler.resimler(ekler)

        self.transport.tur_gonder(f"{context}\n\n<request>\n{metin}\n</request>",
                                  gorsel=gorsel)

    def iptal(self) -> None:
        if self._arka_is is not None:
            block, result, _ = self._background_drop()
            # Nothing is sent now; the next message carries the result.
            self._remember_result(block, result.modele_metin())
            self._waiting = []
            self.mesaj.emit("sistem", "Background measurement cancelled. The "
                                      "result goes to the AI with your next "
                                      "message.")
            self.gunluk.sistem("BACKGROUND measurement cancelled")
            return
        self.transport.iptal()

    def yeni_sohbet(self) -> None:
        self.transport.yeni_oturum()
        self.executor.namespace_temizle()
        self._tk_total = 0
        self._turn_count = 0
        self._context_reset()
        # New session = NEW FILE. The "1 session = 1 log" rule.
        self.gunluk.oturum_ac(self.transport.oturum)
        self.mesaj.emit("sistem", "New chat started — previous context forgotten.")
        self.bilgi_satiri.emit("", "")

    def sohbeti_surdur(self, oturum: str, dosya) -> None:
        """Returns to an old chat picked from the library.

        Two deliberate differences from `yeni_sohbet`, and both are
        intentional:
        - we do NOT clear the namespace; the user keeps working in the
          same FreeCAD document, wiping their variables helps nothing.
        - the log does NOT open a new file, it continues the old one (see
          `sohbet_log.dosyaya_devam`) — one chat, one file.

        The counters reset: the token total and the turn count count THIS
        session's turns; our counter does not know the inherited history,
        and pretending it does would produce a false number.
        """
        self.transport.oturumu_surdur(oturum)
        self._tk_total = 0
        self._turn_count = 0
        # The old chat's lists describe the document as it WAS; the first
        # turn sends a full one.
        self._context_reset()
        try:
            self.gunluk.dosyaya_devam(oturum, dosya)
        except Exception as e:                                   # noqa: BLE001
            log.uyari(f"could not continue the log: {e}")
        self.executor.oturumu_ayarla(oturum)
        self.bilgi_satiri.emit("", "")

    # -- full-auto ---------------------------------------------------------

    def full_auto_ayarla(self, acik: bool) -> None:
        """The panel's Full-auto button.

        Turning it on also runs the cards of the last reply that are still
        waiting: the user presses it exactly when a card is in front of them.
        Turning it off lets the current turn finish; its card then waits for
        Run as usual.
        """
        self.full_auto = bool(acik)
        self._auto_runs = 0
        self._auto_wait_told = False
        if self.full_auto:
            self._auto_timer.start(0)
        else:
            self._auto_timer.stop()

    @staticmethod
    def _doc_name() -> str:
        import FreeCAD as App

        doc = App.ActiveDocument
        return doc.Name if doc is not None else ""

    @staticmethod
    def _dialog_open() -> bool:
        """Is the user inside a sketch or a task dialog right now?"""
        try:
            import FreeCADGui as Gui
            return bool(Gui.Control.activeDialog())
        except Exception:                                        # noqa: BLE001
            return False

    def _auto_stop(self, reason: str) -> None:
        self.mesaj.emit("sistem", "Full-auto paused: " + reason)
        self.gunluk.sistem("FULL-AUTO paused: " + reason)

    def _auto_step(self) -> None:
        """Runs the next waiting block without the user.

        Goes through the timer, never straight from _turn_done: the card gets
        painted first and a click on the button between two steps counts.

        With Run, the user's eyes made sure of three things that nobody
        checks here, so the host does: it is still the document the code was
        written for, the user is not in the middle of an edit (our
        transaction would close theirs), and the chain ends some day.
        """
        if not self.full_auto or not self._waiting or self.mesgul_mu():
            return
        now = self._doc_name()
        if not now:
            self._auto_stop("no document is open. Create one (File > New), "
                            "then press Run on the last card.")
            return
        if now != self._turn_doc:
            self._auto_stop(
                f"the active document is now “{now}”, but this step was "
                f"written for “{self._turn_doc or 'no document'}”. Go to the "
                "right document and press Run on the last card.")
            return
        if self._auto_runs >= _AUTO_LIMIT:
            self._auto_stop(f"{_AUTO_LIMIT} runs in a row. Press Run on the "
                            "last card to let it go on.")
            return
        if self._dialog_open():
            if not self._auto_wait_told:
                self._auto_wait_told = True
                self.mesaj.emit("sistem", "Full-auto is waiting: close the "
                                          "sketch or task dialog you have open.")
            self._auto_timer.start(1000)
            return
        self._auto_wait_told = False
        self._auto_runs += 1
        self.gunluk.sistem(f"FULL-AUTO run {self._auto_runs}")
        block = self._waiting[0]
        self.calisma_basliyor.emit(block)
        self.blogu_calistir(block, kullanici_mi=False)

    def _remember_result(self, block: blocks.KodBloku, text: str) -> None:
        self._earlier_results.append(f"[{block.baslik or 'code block'}]\n{text}")

    def _auto_blocked(self) -> None:
        """The repeat guard stopped a full-auto run. With Run this is a
        question to the user; here only the model can answer it, by the same
        rule: asking for it a second time means it is wanted."""
        self._waiting = []
        self.gonder(
            "Your code block was NOT run: exactly the same code ran a moment "
            "ago, and running it again would add a second copy on top. If "
            "that step is already done, go on with the next one, or finish "
            "without a code block. If you really need it again (a "
            "measurement, for example), send the same block once more and it "
            "will run.", kullanici_mi=False)

    # -- background measurement --------------------------------------------

    def _background_start(self, block, result, kullanici_mi: bool) -> bool:
        pairs = getattr(result, "ertelenen", None)
        if not pairs or self.transport.mesgul_mu():
            return False
        import FreeCAD as App

        if not self._arka.basla(App.ActiveDocument, pairs):
            return False
        self._arka_is = (block, result, kullanici_mi)
        self.gunluk.sistem(f"BACKGROUND measurement of {len(pairs)} pairs")
        self.durum.emit("calisiyor")
        self.asama.emit(f"measuring {len(pairs)} more pairs in the background")
        return True

    def _background_drop(self):
        """Stops it and gives back what was waiting for it."""
        waiting, self._arka_is = self._arka_is, None
        self._arka.durdur()
        if waiting is not None:
            self.durum.emit("bosta")
        return waiting

    def _background_done(self, ozet: dict) -> None:
        waiting = self._background_drop()
        if waiting is None:
            return
        block, result, kullanici_mi = waiting
        result.arka = arka_olcum.metin(ozet)
        result.arka_gecis = sum(1 for d in ozet["sonuclar"] if d["gecis"])
        self.mesaj.emit("sistem", result.arka)
        self.gunluk.sistem(result.arka)
        self._after_run(block, result, kullanici_mi)

    # -- running -----------------------------------------------------------

    def blogu_calistir(self, blok: blocks.KodBloku,
                       kullanici_mi: bool = True) -> None:
        """When 'Run' is pressed in the panel, or from _auto_step."""
        if kullanici_mi:
            self._auto_runs = 0
        if self._arka_is is not None:
            # Run on another card: the document changes now, so what is being
            # measured is out of date. Its result rides on the next turn.
            block, result, _ = self._background_drop()
            self._remember_result(block, result.modele_metin())
        self._waiting = [b for b in self._waiting if b is not blok]
        self.gunluk.kod(blok.kod, blok.baslik)
        redo_vardi = self._redo_count()
        result = self.executor.calistir(blok.kod, blok.baslik)
        self.gunluk.calisma(result)
        # WORK HAPPENED IN BETWEEN: the visual counter counts the
        # "look - look again" chain, not "look - change - look again"
        # (see _send_visual). If code ran, there is something new to look
        # at.
        if not result.engellendi:
            self._visual_turns = 0
            self._last_added = list(getattr(result, "eklenen", None) or [])
        # Code that runs AFTER an undo burns the redo stack (measured, see
        # ileri_al). Don't let it vanish silently: the user thinks they can
        # get back to what they undid, and pressing the button finds an
        # empty stack.
        if redo_vardi and self._redo_count() == 0:
            self.mesaj.emit("sistem",
                            f"Redo history cleared ({redo_vardi} steps) "
                            "— a new change was made on top.")
            self.gunluk.sistem(f"REDO STACK CLEARED ({redo_vardi} steps)")
        self.calisma_sonucu.emit(result)

        try:
            import FreeCADGui as Gui
            Gui.updateGui()
        except Exception:
            pass

        # The repeat guard stopped it, so the code NEVER ran. That is not
        # an error, it is a question asked of the user; telling the model
        # "your code crashed" would send it pointlessly looking for another
        # way.
        if result.engellendi:
            if self.full_auto and not kullanici_mi:
                self._auto_blocked()
            return

        if not self._background_start(blok, result, kullanici_mi):
            self._after_run(blok, result, kullanici_mi)

    def _after_run(self, blok, result, kullanici_mi: bool) -> None:
        """What happens with the result, once everything is measured."""
        if self.full_auto:
            if result.basarili:
                # The two budgets are per STEP here. They reset with a user
                # message, and in full-auto there is none for the whole job.
                self._repair_turns = self._undo_turns = 0
                self._last_error = ""
                if self._waiting:
                    # Another block of the same reply comes first; its turn
                    # carries this result too.
                    self._remember_result(blok, result.modele_metin())
                    self._auto_timer.start(0)
                    return
            else:
                for b in self._waiting:
                    self._remember_result(
                        b, "NOT RUN, because the block before it failed.")
                self._waiting = []

        # The model wanted to SEE this code's RESULT. Capturing now: the
        # code ran, the 3D is current. updateGui() was called above so the
        # image contains the new geometry.
        if self._visual_pending:
            if result.basarili:
                # If there is output it RIDES ON the same turn — spending a
                # separate turn is pointless and the model should see the
                # two messages in order, together.
                self._send_visual("\n".join(
                    x for x in (result.cikti, result.arka) if x) or (
                    "(the code ran and printed nothing)" if self.full_auto
                    else ""))
                return
            # The code blew up, the operation was rolled back — there is
            # nothing new to show.
            self._visual_pending = False

        if not result.basarili:
            self._auto_repair(result)
        elif (self.full_auto or result.cikti or result.arka_gecis
              or getattr(result.dogrulama, "bulgular", None)):
            # A geometry finding goes back even if the code printed nothing:
            # the panel showed it to the user but the model never heard of it
            # and planned its next step on a broken part. In full-auto every
            # result goes back: a silent step would end the job there.
            self._send_output(result)

    def _send_output(self, result) -> None:
        """The code SUCCEEDED and printed something: send it back to the model.

        WHY. A log review (2026-08-21, item 1) measured this: 8 blocks with
        print() ran, and NONE of their output ever reached the model. The
        executor was capturing the output, writing it to the log, showing
        it in the panel — just never sending it to the model. The "Send
        result to AI" button on the card only appeared when there was a
        WARNING, so there was NO way at all to forward a result that was
        pure output.

        The model's response to that is on record in the log, and this was
        its cost:

          * producing objects in the document to measure something (adding
            a Draft circle to learn a number, then reading its radius a
            turn LATER),
          * deliberately embedding the result in an exception to get it
            back automatically — its own words: "sonucu kasitli bir hataya
            gomup size otomatik olarak geri gelmesini saglayacagim". It
            worked, because the ERROR path was fed automatically and the
            SUCCESS path was not. The model found the one hole the host
            left open.

        Now the success path is fed too; both of those patterns are
        unnecessary. No loop risk with Run: every turn starts with the user
        pressing it. Full-auto does chain, on purpose; _AUTO_LIMIT ends it.
        """
        if self.mesgul_mu():
            return
        self.gunluk.sistem("OUTPUT sent automatically "
                           f"({len(result.cikti)} chars)")
        self.sonucu_gonder(result, kullanici_mi=False)

    # -- auto-repair -------------------------------------------------------

    @staticmethod
    def _error_signature(result) -> str:
        """The last line of the traceback — the error's identity.

        Line numbers and paths can change; if what changes is not the TYPE
        and message of the error, the model keeps hitting the same wall.
        """
        lines = (result.hata_izi or "").strip().splitlines()
        return lines[-1].strip() if lines else ""

    def _auto_repair(self, result) -> None:
        """When the code blows up, the error goes to the model ON ITS OWN.

        WHY. It used to take the user pressing the "Send error to AI"
        button; without the press the model never knew its code had blown
        up. That is exactly the undo problem's (MANTIK 19) pattern: work
        the host could do on its own was being done by a human. The log
        shows the user pressed that button three times — the flow was the
        same every time, the only difference one click and the chance the
        user was looking elsewhere at that moment.

        TWO LIMITS. PLAN M4 said "a 2-attempt budget":

        1. At most _REPAIR_LIMIT automatic turns. Then we stop and hand the
           ball to the user — the button is still there, it can be sent by
           hand.
        2. If the SAME error comes twice, stop IMMEDIATELY. Filling the
           budget is pointless: the model is hitting the same wall and the
           third attempt hits the same spot. This is the real limit, and it
           kicks in earlier than the budget limit.
        """
        signature = self._error_signature(result)

        if signature and signature == self._last_error:
            self._last_error = ""
            self.mesaj.emit("sistem",
                            "The same error repeated; auto-repair "
                            "stopped. Please describe a different "
                            "approach.")
            self.gunluk.sistem("AUTO-REPAIR stopped: same error repeated")
            return

        if self._repair_turns >= _REPAIR_LIMIT:
            self.mesaj.emit("sistem",
                            f"{_REPAIR_LIMIT} auto-repair attempts "
                            "were not enough; stopped. You can continue "
                            "with “Send error to AI”.")
            self.gunluk.sistem("AUTO-REPAIR budget exhausted")
            return

        if self.mesgul_mu():
            return                     # keep the manual-send path open

        self._repair_turns += 1
        self._last_error = signature
        self.mesaj.emit("sistem",
                        f"Error sent to AI automatically "
                        f"({self._repair_turns}/{_REPAIR_LIMIT}).")
        self._send_error(result, kullanici_mi=False)

    # -- undo --------------------------------------------------------------

    def geri_al(self, ai_mi: bool = False) -> tuple[bool, str]:
        """Undoes the last AI change. Returns: (did_it, explanation).

        Both the panel button and the model's GERI-AL marker enter HERE,
        because the dangerous thing is the same in both: WHOSE work is on
        top of the stack.

        The old button called `doc.undo()` unconditionally and was labeled
        "Undo last AI change". If the user had done something by hand after
        the AI's code, the button undid THEIR work — the label was lying.
        Now the top record's prefix is checked.
        """
        import FreeCAD as App

        doc = App.ActiveDocument
        if doc is None:
            return False, "No document is open."
        names = list(getattr(doc, "UndoNames", ()) or ())
        if not names:
            return False, "Nothing to undo."

        top = names[0]
        if not top.startswith(_AI_PREFIX):
            return False, (
                f"The top of the undo stack is not an AI change — it is "
                f"“{top}”, your own edit. Stopped so it is not lost. "
                f"Use Ctrl+Z if you want to undo it yourself.")

        doc.undo()
        try:
            doc.recompute()
        except Exception as e:                                   # noqa: BLE001
            log.uyari(f"recompute after undo: {e}")
        # A stale binding = HARD CRASH risk (see executor.namespace_temizle).
        self.executor.namespace_temizle()
        who = "AI" if ai_mi else "User"
        self.gunluk.sistem(f"UNDO ({who}): {top}")
        return True, top

    @staticmethod
    def _redo_count() -> int:
        """Steps in the redo stack. 0 if there is no document."""
        import FreeCAD as App

        doc = App.ActiveDocument
        if doc is None:
            return 0
        return len(list(getattr(doc, "RedoNames", ()) or ()))

    def ileri_al(self) -> tuple[bool, str]:
        """RE-APPLIES the last undone change. Returns: (did_it, explanation).

        MEASURED (LOG/2026-08-24_3ad4cef1.txt, 12:09:33 -> 12:09:58): the
        user undid a result they had just called "yes, that's what I
        wanted" — three times in six seconds. Then they tried rerunning the
        old code block, got the same error twice ("no bunny or
        Karin_dolgusu" — because the undo had deleted the fill) and the
        session ended there. At that moment FreeCAD's redo stack still held
        THREE records; 25 minutes of work were lost for a missing button.

        UNLIKE GERI-AL, the user's own record can be redone too. The
        asymmetry is deliberate: undoing DELETES work (if the user's effort
        is on top of the stack it destroys it — hence the check there),
        redoing BRINGS BACK. There is nothing for a refusal to protect, so
        only what came back is reported.

        MEASURED — exactly when the redo stack is cleared (FreeCAD 1.1.1):

            empty transaction (commit or abort)   -> KEPT
            read-only code (print only)           -> KEPT
            SyntaxError (transaction never opened) -> KEPT
            operation that CHANGED then aborted  -> CLEARED
            new successful operation             -> CLEARED (normal behavior)

        So the two failed runs in the log had NOT touched the stack; had
        the button existed that day, the work would have come back. Still,
        code that changes things and then blows up burns the stack —
        blogu_calistir says so when it notices.
        """
        import FreeCAD as App

        doc = App.ActiveDocument
        if doc is None:
            return False, "No document is open."
        names = list(getattr(doc, "RedoNames", ()) or ())
        if not names:
            return False, ("Nothing to redo. If you made a new change after "
                           "undoing, the redo history was cleared.")

        top = names[0]
        doc.redo()
        try:
            doc.recompute()
        except Exception as e:                                   # noqa: BLE001
            log.uyari(f"recompute after redo: {e}")
        # A stale binding = HARD CRASH risk — same rationale as in undo.
        self.executor.namespace_temizle()
        self.gunluk.sistem(f"REDO: {top}")
        return True, top

    def _ai_undo(self) -> bool:
        """Carries out the model's GERI-AL request. True: it was undone.

        MEASURED (LOG/2026-08-20_baa70fa4.txt) — the absence of this feature
        caused three separate losses:

          15:32:51  AI: "Ilk adim kod degil: Ctrl+Z ile ... geri don."
          15:46:12  USER: "geri aldim"
                    -> 13 minutes 21 seconds, the session stalled completely.

          16:04:52  AI said the same thing again.
          16:05:20  AI: "GERI ALINDIGININ VARSAYIP devam ediyorum"
                    -> and wrote code on top of that assumption. The user
                       said "tamam"; whether that meant "I undid it" or "go
                       on" is unclear. The model wrote code against a state
                       it could not verify.

        The third is the real one: this is not a speed problem, it is a
        CORRECTNESS problem.
        """
        if self._undo_turns >= _UNDO_LIMIT:
            self.mesaj.emit("sistem",
                            f"The AI asked to undo {_UNDO_LIMIT} times in a "
                            "row; stopped. You can tell it where to go "
                            "back to.")
            return False

        done, note = self.geri_al(ai_mi=True)
        if done:
            self._undo_turns += 1
            self.mesaj.emit("sistem", f"AI undid: {note}")
            return True

        # FAILED. The model THINKS its request was carried out and will
        # build its next step on that assumption — measured loss #3
        # itself. So we don't stay silent: one automatic turn is spent
        # telling the model what did not happen. On success no turn is
        # SPENT, because there the model's assumption is already right.
        self.mesaj.emit("sistem", "The AI asked to undo but it was not done: "
                                  + note)
        self.gunluk.sistem("UNDO refused: " + note)
        self.gonder(
            "Your undo request was NOT carried out. Reason: " + note +
            "\nThe document is unchanged. Do NOT assume it was undone. "
            "Either ask the user in one sentence what they want, or give "
            "a step that continues from the current state.",
            kullanici_mi=False)
        return False

    def sonucu_gonder(self, sonuc, kullanici_mi: bool = True) -> None:
        """Sends an execution result (output and console warnings included) to the model.

        The user's request: "let the AI see the warning and info codes too,
        the orange parts." FreeCAD's console warnings usually don't raise;
        the code looks successful but something went wrong.

        If there is output, _send_output gets here on its own; the button is
        only needed when the user wants to send something extra.
        """
        self.gonder(
            "The code you just gave was run. The result is below, "
            "including its print() output and warnings from FreeCAD's own "
            "console. If something is wrong, say what went wrong and give "
            "ONLY the first step of the fix; if not, confirm in one sentence "
            "— if a number was asked for, state the number directly — and "
            "if your plan has steps left, give the NEXT step's block in this "
            "same reply instead of asking the user to type 'continue'.\n\n"
            f"<execution_result>\n{sonuc.modele_metin()}\n</execution_result>",
            kullanici_mi=kullanici_mi)

    def hatayi_gonder(self, sonuc) -> None:
        """The panel's "Send error to AI" button.

        The button is still there after auto-repair (see _auto_repair)
        kicked in: when the budget is spent or the same error repeats, the
        user may still want to send it.
        """
        self._send_error(sonuc, kullanici_mi=True)

    def _send_error(self, result, kullanici_mi: bool) -> None:
        self.gonder(
            "The code you just gave failed when run on the live document. "
            "The transaction was rolled back, the document is unchanged. "
            "Give a corrected COMPLETE block; do not apologise or pad the "
            "explanation. If the error calls for it, choose a DIFFERENT "
            "approach instead of retrying the same one.\n\n"
            f"<execution_error>\n{result.hata_izi.strip()}\n</execution_error>",
            kullanici_mi=kullanici_mi)

    # -- internal ----------------------------------------------------------

    def _text_chunk(self, chunk: str) -> None:
        # We don't open the live box until the first chunk arrives; on
        # codeless/empty replies it should not leave an empty bubble.
        if not self._streaming:
            self._streaming = True
            self.akis_basladi.emit()
        self.akis_parcasi.emit(chunk)

    def _turn_done(self, result: TurSonucu) -> None:
        if self._streaming:
            self.akis_bitti.emit()
            self._streaming = False

        if result.hata_mi:
            self.mesaj.emit("sistem", result.aciklama or "Unknown error.")
            self.gunluk.sistem("ERROR: " + (result.aciklama or "unknown"))
            self.bilgi_satiri.emit("hata", result.aciklama or "")
            # A failed or cancelled turn may never have reached the model:
            # the next one carries the full object list.
            self._nesne_hafizasi.sifirla()
            return

        self._turn_count += 1
        self._tk_total += result.tk_toplam
        self._watch_context(result)

        plain, found = blocks.ayikla(result.metin)

        # Is GORSEL-KONTROL wanted? We don't show the marker to the user —
        # it is a protocol word, not part of the message.
        visual_match = _VISUAL_MARKER.search(plain or "")
        visual_requested = visual_match is not None
        if visual_requested:
            # "GORSEL-KONTROL 3" = the model itself asked for three angles
            # (it made a big change and doesn't trust a single frame).
            self._visual_multi = bool(visual_match.group(1))
            # "YAKIN Name1,Name2" = zoom the camera in on them.
            names = (visual_match.group(2) or "").strip()
            self._visual_closeup = [a for a in names.split(",")
                                    if a][:_CLOSEUP_MAX]
            plain = _VISUAL_MARKER.sub("", plain).strip()
        elif _VISUAL_KEYWORD.search(plain or ""):
            # The marker is there but not in place. We don't leave the
            # channel SILENT: it goes into the log and rides the next
            # automatic prompt as a note (see gonder).
            self._visual_warning = True
            self.gunluk.sistem("GORSEL-KONTROL marker was not at the end "
                               "of the reply — no image sent, the model "
                               "will be told")

        undo_requested = _UNDO_MARKER.search(plain or "") is not None
        if undo_requested:
            plain = _UNDO_MARKER.sub("", plain).strip()

        if plain:
            self.mesaj.emit("ai", plain)
        elif not found:
            self.mesaj.emit("ai", "(empty reply)")

        # Undoing comes BEFORE the code cards. The same reply can hold both
        # "undo that" and the corrected code; when the user presses Run the
        # document must be at the right point.
        undone = self._ai_undo() if undo_requested else False

        for block in found:
            self.oneri.emit(block)
        # Code that came with a REFUSED undo was written for a state the
        # document is not in; full-auto must not run it.
        self._waiting = [] if undo_requested and not undone else list(found)

        self.gunluk.oturum_ac(result.oturum or self.transport.oturum, result.model)
        # SPENDING and CONTEXT go into the log separately; folding both
        # into one number produced the jump that showed context at 2x.
        # `api=` is here too: if the jump happens again, the cause is
        # visible in the log.
        usage = f"{result.tk_toplam} token · context {result.tk_baglam}"
        if result.api_cagrisi > 1:
            usage += f" · api={result.api_cagrisi}"
        self.gunluk.ai(result.metin, result.model, result.sure_ms / 1000.0, usage)

        self.bilgi_satiri.emit(*self._status_line(result, len(found)))

        if visual_requested:
            if found:
                # There is code: capturing now would show the old state.
                # It will be captured after it runs (see blogu_calistir).
                self._visual_pending = True
            else:
                self._send_visual()

        if self.full_auto:
            if undone and not found:
                # With Run the user picks it up from here; nobody would now.
                self.gonder(
                    "Your undo was carried out; the document below is the "
                    "state after it. Give the corrected step now, or say in "
                    "one line that the job is finished.", kullanici_mi=False)
            else:
                self._auto_timer.start(0)

    # -- visual check ------------------------------------------------------

    def _overlap_text(self, names: list[str]) -> str:
        """Overlap measurement of the close-up objects — as text.

        Why the host does it instead of asking the model: measured
        (MANTIK 39), the model looked at the image, said "no overlap", and
        was wrong. The moment it wants a closer look, we HAND it the right
        answer; it spends no extra turn and there is no chance of
        forgetting.

        FOCUS MODE (2026-08-27). This used to put the objects in a list and
        call `cakisma_kontrol(*all of them)` which — contrary to its
        docstring — scanned the WHOLE document. Measured
        (LOG/2026-08-27_9564dc71.txt): 44 objects, 946 pairs, the 2 s
        budget ran out, **431 pairs never measured**, and most of the 38
        returned lines were hidden cutting bases — i.e. the answer asked
        for never came, noise did.

        Now `odak=` is used: only pairs involving the close-up object. Same
        document: 16 pairs, 0.38 s, 2 lines.
        """
        try:
            import FreeCAD as App

            from .execution import olcum

            doc = App.ActiveDocument
            if doc is None:
                return ""
            objects = [doc.getObject(a) for a in names]
            objects = [o for o in objects if o is not None]
            if not objects:
                return ""
            if len(objects) == 1:
                # One object: the pairs that INVOLVE it. The candidates are
                # found by cakisma_kontrol itself and the consumed ones are
                # filtered out (see kesif.tuketilmis_mi).
                result = olcum.cakisma_kontrol(odak=objects[0], yaz=False)
                return result.get("satir", "")
            # More than one object was EXPLICITLY asked for: exactly those
            # are measured, no filtering — the model gets what it asked.
            result = olcum.cakisma_kontrol(*objects, yaz=False)
            return result.get("satir", "")
        except Exception as e:                                   # noqa: BLE001
            log.uyari(f"close-up overlap measurement failed: {e}")
            return ""

    def _output_instead_of_visual(self, output: str, reason: str) -> None:
        """The visual could not be sent. THE OUTPUT WAS RIDING ON IT — don't swallow that too.

        MEASURED (LOG/2026-08-24_3ad4cef1.txt, 12:03:26): after a
        successful run NOTHING landed in the log — neither output nor
        visual. The cause was the visual budget, but the bill went to the
        output: the output RIDES ON this call (see blogu_calistir), and
        when the visual path returned early,
        `dolgu alani: 3080 mm2 | cakisma: 0.00 mm2` went with it. The
        model got zero feedback about a successful run.

        And now the suppression is ALSO written to the LOG. It used to go
        only to the panel via `mesaj.emit`; every other suppression path
        (e.g. "AUTO-REPAIR budget exhausted") writes to the log. So someone
        reviewing the log later could find no reason for that gap.
        """
        self.gunluk.sistem("IMAGE NOT SENT: " + reason)
        if not output:
            return
        self.gunluk.sistem(f"OUTPUT sent anyway ({len(output)} chars)")
        self.gonder(
            "The code you just gave was run; its output is below. The 3D "
            "image you asked for could NOT be sent (" + reason + "), so do not "
            "talk as if you had looked at it. Continue with the numbers you "
            "have if you can; if you really need to look, ask the user to "
            "describe what you need to see.\n\n"
            f"<execution_result>\n{output}\n</execution_result>",
            kullanici_mi=False)

    def _frame_count(self) -> tuple[bool, str]:
        """Three frames or one — THE HOST DECIDES, not the model.

        WHY IT CHANGED (measured, LOG/2026-08-27_9564dc71.txt). The old rule
        was "three frames if the model says 'GORSEL-KONTROL 3'", i.e. the
        decision was the model's. Result: **27 of 30** visual sends were
        three frames (90%), and the ratio stayed 90% even AFTER the
        contract said "three frames is not the default". One system-prompt
        line does not beat 40 examples in the model's own context. If the
        rule doesn't hold, move it to where it gets enforced.

        The cost was measured: 30 sends, 916 KB, ~30 KB per turn on
        average, and it grows as the model gets complicated (22 KB in the
        first half, 47 KB in the second) — roughly a third of the context
        window.

        The gain was not measured, because there IS none: in 7 of the 30
        turns with a visual return the model found a problem, and in **all
        seven** the evidence was a printed number (bbox, volume,
        cakisma_kontrol) — things like a "0.2 mm overhang" are invisible at
        4 px/mm anyway. There is not a single finding the image caught on
        its own.

        The three-frame allowance is granted in two cases:
          * the last block added NEW OBJECTS — something sits in space
            whose position was never proven; one angle doesn't settle "is
            it floating"; or
          * this is the second look in a row — the first frame didn't
            settle the question.
        With neither, a single frame goes out and the model is told WHY it
        is a single frame; otherwise it repeats the same request.
        """
        asked = self._visual_multi
        new_objects = bool(self._last_added)
        second_look = self._visual_turns >= 1
        if new_objects or second_look:
            return True, ""
        if asked:
            return False, (
                "\n\nNOTE: you asked for three frames, one was sent — no "
                "new object was added this turn (you changed an existing "
                "one) and this is the first look. Three frames eat a large "
                "part of the context window, and it was measured that "
                "NUMBERS give the findings anyway. If one frame is not "
                "enough, measure in the next block: bbox, volume, "
                "check_overlap(focus=...). If you really need the angles, "
                "end your reply with GORSEL-KONTROL 3 again; the second look "
                "gets them.")
        return False, ""

    def _send_visual(self, output: str = "") -> None:
        """Captures the 3D view and sends it to the model. Never stays silent on failure.

        If `output` is given it rides on the same message: when the code
        both printed something and a visual was asked for, spending two
        turns makes no sense.
        """
        self._visual_pending = False

        # THE VISUAL IS OFF (see VISUAL_ENABLED). It sits at the very top
        # so that none of the counters below get polluted; when it is
        # switched back on, the old behavior returns as it was.
        #
        # The model may still ask (old habit, even if the contract no
        # longer has the clause). So we do NOT STAY SILENT: the output is
        # sent and it is told not to talk as if it had looked at the image.
        if not VISUAL_ENABLED:
            self._visual_multi = False
            self._last_added = []
            self._visual_closeup = []
            self._output_instead_of_visual(
                output, "visual system is off — measure instead")
            return

        # LOOP SAFETY: the model can look at a picture and ask for another
        # one. Two turns are enough; on the third we stop and hand the ball
        # to the user.
        #
        # WHAT THE COUNTER COUNTS. Only BACK-TO-BACK looks with no work in
        # between. It resets when code runs (see blogu_calistir), because
        # the guard's target was "look and look again", not "look - change -
        # look again". Measured (LOG/2026-08-24_3ad4cef1.txt): Opus looked
        # at 11:46 / 11:53 / 11:58, gave a GERI-AL and wrote new code
        # between every look — exactly the loop we want — and was punished
        # on the fourth because the budget was full.
        if self._visual_turns >= _VISUAL_LIMIT:
            self.mesaj.emit("sistem",
                            f"The AI asked for a visual check {_VISUAL_LIMIT} "
                            "times in a row; stopped. You can describe "
                            "what it should look at.")
            self._output_instead_of_visual(
                output, f"asked {_VISUAL_LIMIT} times in a row, stopped")
            return

        if not gorunum.yakalanabilir_mi():
            self.mesaj.emit("sistem",
                            "The AI wanted to see the 3D view but there "
                            "is no active 3D window. Open a document and retry.")
            self._output_instead_of_visual(output, "no open 3D window")
            return

        multi_angle, frame_note = self._frame_count()
        self._visual_multi = False
        # The allowance is used ONCE. Without clearing, an object added in
        # a previous turn would keep granting the three-frame allowance to
        # later looks.
        self._last_added = []
        closeup = list(self._visual_closeup)
        self._visual_closeup = []

        if closeup:
            # CLOSE-UP. A general frame doesn't show fine work: on a 201 mm
            # model a 900x640 frame is ~4 px/mm, so a 0.6 mm part is 2
            # pixels (measured, MANTIK 39). The camera moves in on the
            # object.
            frames = gorunum.yakala_yakin(closeup, cok_aci=multi_angle)
            if not frames:
                # If we couldn't zoom in we do NOT stay silent: we fall
                # back to the normal frame and tell the model (in the prompt
                # text below).
                single = gorunum.yakala()
                frames = [single] if single else []
                closeup_fell_back = True
            else:
                closeup_fell_back = False
        elif multi_angle:
            frames = gorunum.yakala_cok()
            closeup_fell_back = False
        else:
            single = gorunum.yakala()
            frames = [single] if single else []
            closeup_fell_back = False

        if not frames:
            self.mesaj.emit("sistem",
                            "The AI asked for the 3D view but the capture "
                            "failed (details in the Report view).")
            self._output_instead_of_visual(output, "capture failed")
            return

        data = frames if len(frames) > 1 else frames[0]
        size_bytes = sum(len(k) for k in frames)
        label = (f"{len(frames)}-angle view" if len(frames) > 1
                 else "3D view")

        self._visual_turns += 1
        closeup_suffix = f", CLOSE-UP: {', '.join(closeup)}" if closeup else ""
        self.mesaj.emit("sistem",
                        f"{label} sent to AI ({size_bytes // 1024} KB"
                        f"{closeup_suffix}).")
        self.gunluk.sistem(f"GORSEL-KONTROL: {len(frames)} frame(s) sent "
                           f"({size_bytes} bytes){closeup_suffix}")
        if len(frames) > 1:
            prompt = (f"The 3D images you asked for are attached, from "
                      f"{len(frames)} angles: 1) the angle the user sees on "
                      f"screen, 2) FRONT view (from -Y), 3) TOP view (from "
                      f"+Z). Look at all three — what one angle hides (whether "
                      f"something floats, whether an alignment is off) shows "
                      f"in the others. Then: if it looks right, confirm in one "
                      f"sentence; if something is wrong, say what and give "
                      f"ONLY the first step of the fix.")
        else:
            prompt = ("The 3D image you asked for is attached. Then: if it "
                      "looks right, confirm in one sentence; if something is "
                      "wrong, say what and give ONLY the first step of the "
                      "fix. If one angle is not enough to be sure, do not "
                      "guess: end your reply with GORSEL-KONTROL 3 to look "
                      "from three angles.")
        # If the host reduced three frames to one, we say WHY. Reducing it
        # silently pushes the model to repeat the same request.
        prompt += frame_note

        # THE MEASUREMENT GOES WITH THE CLOSE-UP. The user's decision:
        # "look closely and examine in detail" + the number alongside the
        # image. The overlap question doesn't settle with the image anyway
        # (MANTIK 39), so the same message also carries the deterministic
        # answer — no extra turn spent.
        if closeup:
            prompt = (f"CLOSE-UP: the camera zoomed in on — "
                      f"{', '.join(closeup)}. " + prompt)
            if closeup_fell_back:
                prompt += ("\n\nNOTE: the camera could not zoom in, this frame "
                           "is the GENERAL view (details in the Report view).")
            overlap_text = self._overlap_text(closeup)
            if overlap_text:
                prompt += ("\n\nDETERMINISTIC overlap measurement of the same "
                           "objects (the image cannot settle this, this does):\n"
                           f"<execution_result>\n{overlap_text}\n"
                           "</execution_result>")
        if output:
            prompt += (f"\n\nprint() output of the same code:\n"
                       f"<execution_result>\n{kirp(output)}\n"
                       f"</execution_result>")
        self.gonder(prompt, gorsel=data, kullanici_mi=False)

    def _watch_context(self, result: TurSonucu) -> None:
        """Makes compaction VISIBLE, and warns before it comes.

        Two ways to know the chat was summarised: the CLI's own
        `compact_boundary` event (transport.ozetleme), or — when that does
        not arrive (Codex, an older CLI) — the context falling to less than
        half in one turn. Nothing else makes it fall: a new or resumed chat
        resets the counter first (_context_reset).
        """
        now = int(result.tk_baglam or 0)
        prev = self._prev_context
        compaction = result.ozetleme
        if (compaction is None and prev >= 100_000
                and 0 < now < prev * 0.5):
            compaction = {"tetik": "inferred from context size",
                          "once": prev, "sonra": now}
        if now:
            self._prev_context = now
        if compaction:
            before = compaction.get("once") or prev
            after = compaction.get("sonra") or now
            self.gunluk.sistem(
                f"CONTEXT COMPACTED ({compaction.get('tetik', 'auto')}): "
                f"{before} -> {after} tokens")
            self.mesaj.emit(
                "sistem",
                f"Claude Code summarised this chat to free space "
                f"({_short_num(before)} → {_short_num(after)} tokens). "
                f"Details of earlier turns may be lost; if the AI forgets a "
                f"decision, remind it — or start a new chat for the next big "
                f"task.")
            # The earlier lists were summarised away: the next turn sends
            # the full one, with a note.
            self._nesne_hafizasi.sifirla()
            self._compaction_note = True
            self._context_warned = True
            return
        if (not self._context_warned and not config.codex_mi()
                and now >= config.BAGLAM_UYARI_ESIGI):
            self._context_warned = True
            self.gunluk.sistem(f"CONTEXT WARNING shown at {now} tokens")
            self.mesaj.emit(
                "sistem",
                f"This chat is long ({_short_num(now)} tokens of context). At "
                f"about {config.OZETLEME_NOKTASI // 1000}k Claude Code "
                f"summarises it automatically and details of earlier turns "
                f"can be lost. If a big task is still ahead, a new chat is "
                f"safer — the document stays as it is.")

    def _status_line(self, turn: TurSonucu, block_count: int) -> tuple[str, str]:
        """Bottom status bar text + tooltip.

        Dollars are NOT shown, tokens are: the subscription doesn't charge
        dollars, that number was only the "at API prices" equivalent and it
        was misread as "I'm spending money". Tokens are the resource
        actually used.
        """
        parts = [f"{turn.sure_ms / 1000:.1f} s"]
        if turn.model:
            parts.append(turn.model)
        parts.append(f"{_short_num(turn.tk_toplam)} token")
        # CONTEXT FULLNESS. The CLI doesn't report the limit (all of the
        # init and result fields were scanned), so the model's catalog value
        # is written as a constant — see config.BAGLAM_SINIRI. The used side
        # is a real measurement.
        codex = turn.model in config.CODEX_MODELLER
        limit = turn.ham.get("modelContextWindow") if codex else config.BAGLAM_SINIRI
        if limit:
            label = _short_num(limit) if codex else config.baglam_siniri_kisa()
            parts.append(f"{_short_num(turn.tk_baglam)}/{label} context")
        # We don't write "0 code blocks": noise that carries no information,
        # the user was right to call it "what's that, delete it if it's
        # useless". It is meaningful when above zero.
        if block_count:
            parts.append(f"{block_count} code block" + ("s" if block_count > 1 else ""))

        tooltip = (["Codex CLI", f"Context: {turn.tk_baglam:,} tokens"] if codex else [
            "Runs through your Claude Code subscription "
            "(drawn from its monthly Agent SDK credit).",
            "",
            f"Context: {turn.tk_baglam:,} / {config.BAGLAM_SINIRI:,} tokens",
            "  (input + cache; output does not count)",
            "  Limit is the model's catalog value - the CLI does not report it.",
            f"  Claude Code summarises the chat by itself at about "
            f"{config.OZETLEME_NOKTASI // 1000}k (measured);",
            "  details of earlier turns can be lost then.",
        ]) + [
            "",
            "This turn:",
            f"  input            {turn.tk_girdi:>9,}",
            f"  cache read       {turn.tk_onbellek_okuma:>9,}   (cheap)",
            f"  cache write      {turn.tk_onbellek_yazma:>9,}",
            f"  output           {turn.tk_cikti:>9,}",
            f"  TOTAL            {turn.tk_toplam:>9,}",
            "",
            f"This chat so far: {self._tk_total:,} tokens / {self._turn_count} turns",
        ]
        if turn.maliyet_usd:
            tooltip += ["",
                        f"At API prices this would cost ~${turn.maliyet_usd:.3f} -",
                        "covered by your plan's credit until it runs out."]
        if self.gunluk.dosya:
            tooltip += ["", f"Chat log: {self.gunluk.dosya}"]

        log.ayik(" · ".join(parts))
        return " · ".join(parts), "\n".join(tooltip)
