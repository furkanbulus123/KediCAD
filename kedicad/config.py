"""Settings — stored in FreeCAD's own parameter store.

FreeCAD settings are read/written with `App.ParamGet(...)` and persist in
user.cfg; we do not invent a separate settings file. Keys:

    Model            chosen in the panel, see MODELLER
    Efor             "low" | "medium" | "high"      amount of thinking, see EFORLAR
    Timeout          seconds — NOT total time, SILENCE time (see below)
    RunLimit         seconds the AI's code may run before it is stopped (0 = off)
    Debug            verbose logging
    ClaudeExe        claude.exe path set by hand (empty = find automatically)
    MaxBudgetUsd     0 = unlimited; >0 is passed as --max-budget-usd
    PanelYuzde       panel width on first open, as % of the main window (see below)
    ShowEverywhere   the cat button in every workbench (off by default — the
                     Addon Index wants an addon's toolbars in its own workbench)
    Consent          signature of the data-sharing text the user agreed to;
                     empty = nothing may be sent (see izin.py)

REMOVED — `AutoRun`. Its description was "run without confirmation if the
guard is clean", and the GUARD IT RELIED ON WAS NEVER WRITTEN. So turning
it on would have run code with no check at all. It left the reader with a
sense of safety that did not exist.

The panel's Full-auto button (2026-12-22, the user's request) does run code
without confirmation, and there is STILL no guard: its tooltip says so. It is
deliberately not a setting here, so every FreeCAD start begins with it off.
"""

from __future__ import annotations

import os
from pathlib import Path

YOL = "User parameter:BaseApp/Preferences/Mod/KediCAD"

VARSAYILAN = {
    "Model": "opus",
    # Amount of thinking, passed as --effort. See EFORLAR.
    "Efor": "medium",
    # A SILENCE limit, NOT total time. Measured: on a hard request the model
    # thought for 131 s and finished at 166 s — a 180 s clock on total time
    # barely missed it and would have cut a slightly harder reply and
    # reported it as "cancelled". The CLI sends a heartbeat roughly every
    # 1.5 s while thinking (system/thinking_tokens); the longest gap seen
    # was 4.3 s. So 90 s of silence means the process really is dead.
    "Timeout": 90,
    # Longest time one run of the AI's code may take before it is stopped
    # and rolled back (execution/sure.py). 0 = no limit.
    "RunLimit": 300,
    "Debug": False,
    "ClaudeExe": "",
    "HermesExe": "",
    "HermesModel": "",
    "HermesProvider": "",
    "AgyExe": "",
    "MaxBudgetUsd": 0.0,
    # How much room the panel takes on first open. User feedback: "kedicad
    # covers 60% of the screen, make it 40% so 60% shows the model".
    # Measured: the panel was as wide as Qt gave it because its MINIMUM
    # width was 888 px (long button labels in the top row) and it could not
    # get narrower. That floor was lowered first, then this ratio could apply.
    "PanelYuzde": 40,
    # The permanent cat button outside the KediCAD workbench. OFF by default:
    # the Addon Index rule is that an addon keeps its toolbars to its own
    # workbench. Turned on from the KediCAD menu (commands.HerYerdeGoster).
    "ShowEverywhere": False,
    # Signature of the data-sharing text the user agreed to (see izin.py).
    # Empty = not agreed: nothing is sent to the AI service.
    "Consent": "",
    "CodexConsent": "",
    "HermesConsent": "",
    "AgyConsent": "",
}


ESKI_AD = "CADdy"  # the name until v0.3.0, see eski_ayarlari_tasi

_tasima_denendi = False


def _p():
    import FreeCAD as App

    global _tasima_denendi
    p = App.ParamGet(YOL)
    if not _tasima_denendi:
        _tasima_denendi = True
        try:
            eski_ayarlari_tasi(App, p)
        except Exception:
            pass  # a failed copy must never stop the addon; defaults apply
    return p


def eski_ayarlari_tasi(App, yeni, eski_ad: str = ESKI_AD) -> int:
    """Copy settings from the old name, once. Returns how many were copied.

    Until v0.3.0 the addon was called CADdy and stored its settings under
    Mod/CADdy. It was renamed (another CAD program already uses that name),
    so an existing user would otherwise lose their model, effort and panel
    choices. Copies only when the new group is still EMPTY — after that the
    new group wins. The old group is left in place (it is tiny, and removing
    user data is not ours to do). Measured: GetContents() returns
    [(type, name, value), ...] or None for an empty group.
    """
    if yeni.GetContents():
        return 0
    mod = App.ParamGet("User parameter:BaseApp/Preferences/Mod")
    if not mod.HasGroup(eski_ad):
        return 0  # do not create an empty old group just by looking
    yaz_fn = {
        "Boolean": yeni.SetBool,
        "Integer": yeni.SetInt,
        "Float": yeni.SetFloat,
        "String": yeni.SetString,
        "Unsigned Long": yeni.SetUnsigned,
    }
    n = 0
    for tur, ad, deger in mod.GetGroup(eski_ad).GetContents() or []:
        f = yaz_fn.get(tur)
        if f:
            f(ad, deger)
            n += 1
    return n


def metin(anahtar: str) -> str:
    try:
        return _p().GetString(anahtar, VARSAYILAN[anahtar])
    except Exception:
        return VARSAYILAN[anahtar]


def sayi(anahtar: str) -> int:
    try:
        return _p().GetInt(anahtar, VARSAYILAN[anahtar])
    except Exception:
        return VARSAYILAN[anahtar]


def ondalik(anahtar: str) -> float:
    try:
        return _p().GetFloat(anahtar, VARSAYILAN[anahtar])
    except Exception:
        return VARSAYILAN[anahtar]


def bayrak(anahtar: str) -> bool:
    try:
        return _p().GetBool(anahtar, VARSAYILAN[anahtar])
    except Exception:
        return VARSAYILAN[anahtar]


def yaz(anahtar: str, deger) -> None:
    p = _p()
    if isinstance(deger, bool):
        p.SetBool(anahtar, deger)
    elif isinstance(deger, int):
        p.SetInt(anahtar, deger)
    elif isinstance(deger, float):
        p.SetFloat(anahtar, deger)
    else:
        p.SetString(anahtar, str(deger))


# --- shortcuts ------------------------------------------------------------

# Models selectable in the panel: (value, label, tooltip)
#
# The numbers below are from the Opus 5 / Sonnet 5 days, kept for the
# reasoning; the tooltips no longer quote them.
#
# Measured (same prompt, with KediCAD's real argv):
#
#   model   request  total time          thinking  code block
#   opus    simple    8.1 s                     0   yes
#   sonnet  simple   11.8 s                     0   yes
#   opus    hard     77 / 167 / 183 s    3.6k-12k   yes
#   sonnet  hard     21.9 s                   750   NO
#   sonnet  hard    108 s                    7.4k   yes
#
# Two results, both reflected directly in the UI:
#  1) On a simple task sonnet is NOT FASTER - opus does not think there
#     anyway. So a "fast mode" is not a button that always wins, and must
#     not be labelled as one.
#  2) When sonnet finished a hard task quickly, it gave no code at all.
#     Speed is paid for with reliability. The tooltip says this PLAINLY.
#
# What really sets the time is not the model but how much the model decides
# to think, and that depends on the SIZE OF THE REQUEST. Same document, same
# model (opus):
#
#   "add a cat-head logo opposite the handle"             77 / 95 / 157 / 167 / 183 s
#   "add a 20 mm diameter, 3 mm disk opposite the handle"      54.4 / 55.7 s
#
# So splitting the request makes it ~3x faster AND makes the time
# PREDICTABLE (a vague request jumps between 77 and 183). That is why the
# panel suggests splitting the request once the wait gets long (dock._OGUT)
# - a bigger win than a "fast mode" button.
# Layout: (value, SHORT label, FULL label, tooltip).
#
# Why a short label: this box sat in the panel's top row and alone forced
# a 270 px minimum width (measured). The top row set the panel's minimum
# width, so the "make the panel narrower" request was impossible because of
# it. The full label is not lost — it is the tooltip's first line.
#
# The value is an ALIAS: the CLI maps it to its newest model, so the version
# is not written here - it would be wrong on an older or newer CLI. The box
# says just "Opus" (the user's choice, 2026-12-22); the version that actually
# answered is in the chat log.
CODEX_MODELLER = {"gpt-6.2-sol": "Sol", "gpt-6.3-astra": "Astra"}
HERMES_MODELLER = {"hermes": "Hermes"}
AGY_MODELLER = {
    "agy:gemini-4-neon": "Neon",
    "agy:gemini-4-carbon": "Carbon",
    "agy:gemini-4-hydrogen": "Hydrogen",
}
MODELLER = [
    ("opus", "Opus", "Opus (higher quality)",
     "Best for hard or many-part designs."),
    ("sonnet", "Sonnet", "Sonnet (medium quality)",
     "Lighter on your plan. Good for simple parts and small changes."),
    *((key, name, key, "Uses your local Codex CLI session.")
      for key, name in CODEX_MODELLER.items()),
    ("hermes", "Hermes", "Hermes (configured default)",
     "Uses your local Hermes Agent CLI and its configured model/provider."),
    ("agy:gemini-4-neon", "Neon", "Antigravity · Gemini Neon",
     "Uses your local Antigravity CLI (agy) with Gemini 4 Neon."),
    ("agy:gemini-4-carbon", "Carbon", "Antigravity · Gemini Carbon",
     "Uses your local Antigravity CLI (agy) with Gemini 4 Carbon."),
    ("agy:gemini-4-hydrogen", "Hydrogen", "Antigravity · Gemini Hydrogen",
     "Uses your local Antigravity CLI (agy) with Gemini 4 Hydrogen."),
]


# AMOUNT OF THINKING — the real source of latency. Measured (22 turns of two
# real sessions):
#
#   * Output speed is CONSTANT: Sonnet median 78.5, Opus 72.5 tokens/s.
#   * Context does NOT set the latency: 93k context + 92 output = 3.9 s;
#     15k context + 2486 output = 36.8 s. The prompt cache works.
#   * 91-94% of output tokens are THINKING (visible text counted from logs):
#     Sonnet 482 s thinking / 32 s writing, Opus 756 / 74.
#
# So latency ~= output / 75, and nine tenths of that output is thinking. The
# CLI's `--effort` flag controls exactly this. Same prompt, 3 runs (sonnet):
#
#   (default)     109 · 126 · 116 s    median 116.1   9820 output tokens
#   low            37 ·  43 ·  37 s    median  37.0   2774 output tokens
#
# REMOVED — "high". A first single sample came out at 48 s and it was
# written up as "a balanced middle option"; repeated measurement DISPROVED it:
#
#   low            37 ·  43 ·  37 s    median  37.0    2774 output
#   (default)     109 · 126 · 116 s    median 116.1    9820 output
#   high          123 · 130 · 149 s    median 129.6   11408 output
#
# high is SLOWER than the default (0.9x). There is no middle option; the
# table has two ends. That was the price of writing an option from one sample.
#
# Same on Opus: default 87.0 s -> low 44.4 s (2.0x).
#
# CAREFUL — QUALITY WAS NOT MEASURED. That test had no system contract and
# no CLAUDE.md; in a real session the model weighs many more rules. We are
# not saying "low is better", we are saying "thinking is adjustable". The
# choice is the user's.
#
# MEASURED AGAIN with Opus 5.5 / Sonnet 5.5 (2026-12-14, CLI 2.1.346, real
# contract + brief, "design a mug with a handle and a logo", 3 runs each).
# Seconds for the whole reply (step 1 of the job); runs that asked a question first are
# left out (n = runs that wrote code):
#
#             low             medium          high
#   opus      23 (n=2)        25 (n=1)        36 (n=2)
#   sonnet    - (n=0)         23 (n=3)        28 (n=3)
#
# Every code block ran without an error. Sonnet on low asked a question all
# three times. So `high` is back (it no longer loses to the rest by much) and
# medium is the default. Few runs: enough to pick a default, not to promise
# a number in the tooltip. The names are Anthropic's own --effort levels;
# xhigh and max are left out, they cost more time and quota.
EFORLAR = [
    ("low", "Low", "Low effort",
     "Thinks the least. Quick questions, measuring, one-line changes."),
    ("medium", "Medium", "Medium effort (default)",
     "A good balance for most work."),
    ("high", "High", "High effort",
     "Thinks longer. For hard shapes or when a fix keeps failing. Slower."),
]

# Context window. The CLI DOES NOT REPORT IT - every field of the init and
# result lines was checked, the limit is in none of them. So the model's
# catalog value is hard-coded here and marked in the panel as "limit is the
# catalog value"; let us not fake precision.
# Opus 5 and Sonnet 5: 1M tokens.
BAGLAM_SINIRI = 1_000_000

# Where Claude Code SUMMARISES the chat on its own (auto-compact), which is
# what the user actually runs into — not the catalog limit above. MEASURED
# (heykel session, 2026-12-16): compact at 389 607 tokens -> 6 444, 46 s,
# while the panel read "386k/1M" and looked a long way from full. The
# summary keeps the gist and loses details; right after it the model
# re-planned work the user had just undone.
OZETLEME_NOKTASI = 390_000
# Warn once per chat at this size, early enough to start a new chat on
# purpose instead of being summarised mid-task.
BAGLAM_UYARI_ESIGI = 250_000


def baglam_siniri_kisa() -> str:
    n = BAGLAM_SINIRI
    if n >= 1_000_000:
        return f"{n // 1_000_000}M"
    return f"{n // 1_000}k"


def model() -> str:
    d = metin("Model") or VARSAYILAN["Model"]
    return d if d in [m[0] for m in MODELLER] else VARSAYILAN["Model"]


def modeli_ayarla(ad: str) -> None:
    yaz("Model", ad)


def saglayici(ad: str | None = None) -> str:
    m = model() if ad is None else ad
    if m in CODEX_MODELLER:
        return "codex"
    if m in HERMES_MODELLER:
        return "hermes"
    if m in AGY_MODELLER:
        return "antigravity"
    return "claude"


def codex_mi() -> bool:
    return saglayici() == "codex"


def hermes_mi() -> bool:
    return saglayici() == "hermes"


def agy_mi() -> bool:
    return saglayici() == "antigravity"


def agy_model_adi(ad: str | None = None) -> str:
    m = model() if ad is None else ad
    return m.split(":", 1)[1] if m.startswith("agy:") else m


def hermes_model() -> str:
    return metin("HermesModel").strip()


def hermes_provider() -> str:
    return metin("HermesProvider").strip()


def hermes_hedef_ayarla(model_adi: str, saglayici_adi: str = "") -> None:
    yaz("HermesModel", (model_adi or "").strip())
    yaz("HermesProvider", (saglayici_adi or "").strip())


def efor() -> str:
    """Amount of thinking (--effort).

    Up to v0.4.1 an empty string meant "no flag"; it is not in the list any
    more, so an old setting falls back to the default.
    """
    d = metin("Efor")
    return d if d in [e[0] for e in EFORLAR] else VARSAYILAN["Efor"]


def eforu_ayarla(ad: str) -> None:
    yaz("Efor", ad)


def zaman_asimi() -> int:
    """After how many seconds of SILENCE the process counts as dead.

    There is deliberately NO total-time limit: we cannot know in advance how
    long the model will think, and thinking long is not an error.
    """
    d = sayi("Timeout")
    return d if d > 0 else VARSAYILAN["Timeout"]


def calisma_siniri() -> int:
    return max(0, sayi("RunLimit"))


def ayikla_acik() -> bool:
    return bayrak("Debug")


def panel_yuzde() -> int:
    """The panel's share of the main window. Nonsense values fall back to the default."""
    d = sayi("PanelYuzde")
    return d if 10 <= d <= 90 else VARSAYILAN["PanelYuzde"]


def butce_usd() -> float:
    return ondalik("MaxBudgetUsd")


# --- paths ----------------------------------------------------------------

def eklenti_dizini() -> Path:
    """One level above this package, i.e. the addon root directory."""
    return Path(__file__).resolve().parent.parent


def calisma_dizini() -> Path:
    """claude.exe's cwd.

    Why a separate folder: the CLI automatically loads CLAUDE.md from its
    working directory. We put the FreeCAD API guide there so we do not have
    to send it every turn (and it gets cached).
    """
    d = eklenti_dizini() / "workspace"
    d.mkdir(parents=True, exist_ok=True)
    return d


def gecici_dizini() -> Path:
    """Short-lived files written for the model (view screenshots).

    NOT the system temp directory: the Addon Index rules for AI addons say
    files written for the agent are readable only by the current user and
    never placed in shared temporary directories. On Windows %TEMP% is
    per-user already, but on Linux/macOS /tmp is shared — so the addon's own
    folder, closed to other users where the OS supports it.
    """
    d = eklenti_dizini() / ".kedicad-tmp"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


# Folders inside the addon folder that held user data until v0.4.0.
# (old name inside the addon folder, new name inside veri_dizini())
_ESKI_VERI = ((".kedicad-backups", "backups"),
              (".caddy-backups", "backups"),
              ("LOG", "LOG"))
_veri_tasindi = False


def veri_dizini() -> Path:
    """Where the user's own data lives: backups and chat logs.

    NOT the addon folder. The Addon Manager replaces that folder on every
    update, so anything kept there was lost with each new version (pointed
    out by the FreeCAD maintainers, FreeCAD/Addons#194). FreeCAD's user data
    folder survives updates: %APPDATA%/FreeCAD/v1-1/KediCAD on Windows.
    """
    try:
        import FreeCAD as App
        d = Path(App.getUserAppDataDir()) / "KediCAD"
    except Exception:                                            # noqa: BLE001
        d = eklenti_dizini()          # outside FreeCAD (plain unit tests)
    d.mkdir(parents=True, exist_ok=True)
    global _veri_tasindi
    if not _veri_tasindi:
        _veri_tasindi = True
        try:
            eski_verileri_tasi(eklenti_dizini(), d)
        except Exception:                                        # noqa: BLE001
            pass
    return d


def eski_verileri_tasi(eski_kok: Path, yeni_kok: Path) -> int:
    """Moves backups and logs out of the addon folder, once.

    An item is moved only if nothing with that name exists at the target, so
    nothing is ever overwritten; an old folder left empty is removed.
    Returns how many items were moved.
    """
    import shutil

    if Path(eski_kok).resolve() == Path(yeni_kok).resolve():
        return 0
    n = 0
    for eski_ad, yeni_ad in _ESKI_VERI:
        eski = Path(eski_kok) / eski_ad
        if not eski.is_dir():
            continue
        yeni = Path(yeni_kok) / yeni_ad
        yeni.mkdir(parents=True, exist_ok=True)
        for oge in list(eski.iterdir()):
            hedef = yeni / oge.name
            if hedef.exists():
                continue
            shutil.move(str(oge), str(hedef))
            n += 1
        try:
            eski.rmdir()               # only succeeds if it is empty
        except OSError:
            pass
    return n


def yedek_dizini() -> Path:
    """Copies of the document from before the first AI change (see executor._yedek_al).

    The second safety layer. Damage can pile up over a long session and the
    Ctrl+Z stack may not reach back far enough; the copy in this folder is
    the last resort — so it must survive an addon update (see veri_dizini).

    Tests set KEDICAD_LOG_DIR; their backups go there too. They used to land
    here: nearly all of the developer's 246 backups were test documents.
    """
    test = os.environ.get("KEDICAD_LOG_DIR", "").strip()
    d = (Path(test) if test else veri_dizini()) / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def codex_dizini() -> Path:
    """KediCAD's own Codex folder (CODEX_HOME): sign-in and chat history.

    Separate from ~/.codex so that the user's personal Codex setup stays out
    of KediCAD's chats, see transport/codex.py.
    """
    test = os.environ.get("KEDICAD_LOG_DIR", "").strip()
    d = (Path(test) if test else veri_dizini()) / "codex"
    d.mkdir(parents=True, exist_ok=True)
    return d


def log_dizini() -> Path:
    """Root of the chat logs, unless KEDICAD_LOG_DIR overrides it (tests)."""
    return veri_dizini() / "LOG"
