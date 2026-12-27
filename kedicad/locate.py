"""Finds the claude, codex, hermes, and agy commands.

Why the effort: on Windows, `claude` on PATH is usually a `.cmd` or `.ps1`
shim. Handing that to QProcess opens a string of problems (`shell=True`,
COMSPEC, quoting). We find the REAL `claude.exe` next to it or inside the
npm package and run that directly.

On Linux and macOS the command itself is runnable. There the catch is PATH: an
app started from the desktop often lacks ~/.local/bin, where the installer puts
it, so the usual folders are checked too.

The path found is verified once per process and cached (--version takes
1-2 s, not worth paying on every turn).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from . import log

# Do not open a console window on Windows
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_WINDOWS = os.name == "nt"

_onbellek: Path | None = None
_onbellek_denendi = False
_hermes_onbellek: Path | None = None
_hermes_denendi = False
_agy_onbellek: Path | None = None
_agy_denendi = False


class BulunamadiHatasi(RuntimeError):
    pass


def _unix_adaylar(ad: str) -> list[Path]:
    """PATH first, then the usual install folders on Linux and macOS."""
    yol = shutil.which(ad)
    ev = Path.home()
    dizinler = (ev / ".local" / "bin", ev / ".claude" / "local",
                ev / ".npm-global" / "bin", Path("/usr/local/bin"),
                Path("/opt/homebrew/bin"))
    return ([Path(yol)] if yol else []) + [d / ad for d in dizinler]


def _adaylar() -> list[Path]:
    a: list[Path] = []

    # 1) Set by the user by hand: highest priority
    try:
        from . import config

        elle = config.metin("ClaudeExe").strip().strip('"')
        if elle:
            a.append(Path(elle))
    except Exception:
        pass

    if not _WINDOWS:
        return list(dict.fromkeys(a + _unix_adaylar("claude")))

    # 2) npm global install
    appdata = os.environ.get("APPDATA")
    if appdata:
        a.append(Path(appdata) / "npm" / "node_modules" / "@anthropic-ai"
                 / "claude-code" / "bin" / "claude.exe")

    # 3) Typical location of the native installer
    home = os.environ.get("USERPROFILE")
    if home:
        a.append(Path(home) / ".local" / "bin" / "claude.exe")

    # 4) The shim on PATH — if it is .cmd/.ps1, try its sibling .exe
    yol = shutil.which("claude")
    if yol:
        p = Path(yol)
        if p.suffix.lower() == ".exe":
            a.append(p)
        else:
            a.append(p.with_suffix(".exe"))
            # the npm shim usually sits next to node_modules
            a.append(p.parent / "node_modules" / "@anthropic-ai"
                     / "claude-code" / "bin" / "claude.exe")

    # Drop duplicates while keeping the order
    gorulen, temiz = set(), []
    for p in a:
        k = str(p).lower()
        if k not in gorulen:
            gorulen.add(k)
            temiz.append(p)
    return temiz


def _dogrula(exe: Path) -> str | None:
    """Runs --version; returns the version text or None."""
    try:
        s = subprocess.run(
            [str(exe), "--version"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=30, creationflags=_NO_WINDOW,
        )
    except Exception as e:
        log.ayik(f"verification failed {exe}: {e}")
        return None
    if s.returncode != 0:
        return None
    return (s.stdout or "").strip() or None


def claude_exe(yeniden: bool = False) -> Path:
    """Returns the verified path of claude. Raises BulunamadiHatasi if not found."""
    global _onbellek, _onbellek_denendi

    if yeniden:
        _onbellek, _onbellek_denendi = None, False
    if _onbellek is not None:
        return _onbellek
    if _onbellek_denendi:
        raise BulunamadiHatasi(_MESAJ)

    _onbellek_denendi = True
    for aday in _adaylar():
        if not aday.exists():
            continue
        surum = _dogrula(aday)
        if surum:
            log.bilgi(f"claude found: {aday}  ({surum})")
            _onbellek = aday
            return aday
        log.ayik(f"candidate ran but gave no version: {aday}")

    raise BulunamadiHatasi(_MESAJ)


_MESAJ = (
    "Claude Code not found.\n"
    "  Is Claude Code installed?  In a terminal:  claude --version\n"
    "  If it is installed but not found, put its full path in ClaudeExe:\n"
    "  Tools > Edit parameters > BaseApp/Preferences/Mod/KediCAD"
)


def codex_exe() -> Path:
    if not _WINDOWS:
        for aday in _unix_adaylar("codex"):
            if os.access(aday, os.X_OK):
                return aday
        raise BulunamadiHatasi("Codex CLI not found. Check your installation and PATH.")
    # Skip npm command wrappers when launching QProcess.
    yol = shutil.which("codex.exe")
    if yol:
        return Path(yol)
    kokler = [Path(os.environ.get("APPDATA", Path.home())) / "npm"]
    cmd = shutil.which("codex.cmd")
    if cmd:
        kokler.insert(0, Path(cmd).parent)
    for kok in kokler:
        paket = kok / "node_modules" / "@openai" / "codex"
        for alt in (paket / "node_modules" / "@openai", paket.parent):
            for exe in alt.glob("codex-win32-*/vendor/*/bin/codex.exe"):
                if exe.is_file():
                    return exe
    raise BulunamadiHatasi("Codex CLI not found. Check your installation and PATH.")


def _ilk_satir(metin: str | None) -> str:
    for satir in (metin or "").splitlines():
        s = satir.strip()
        if s:
            return s
    return ""


def _hermes_adaylar() -> list[Path]:
    a: list[Path] = []
    try:
        from . import config

        elle = config.metin("HermesExe").strip().strip('"')
        if elle:
            a.append(Path(elle))
    except Exception:
        pass
    ev = Path.home()
    if not _WINDOWS:
        a += _unix_adaylar("hermes")
        a.append(ev / ".hermes" / "hermes-agent" / ".hermes" / "bin" / "hermes")
        return list(dict.fromkeys(a))
    for ad in ("hermes.exe", "hermes"):
        yol = shutil.which(ad)
        if yol:
            a.append(Path(yol))
    home = os.environ.get("USERPROFILE")
    if home:
        h = Path(home)
        a.append(h / ".local" / "bin" / "hermes.exe")
        a.append(h / ".hermes" / "hermes-agent" / ".hermes" / "Scripts" / "hermes.exe")
    return list(dict.fromkeys(a))


def _agy_adaylar() -> list[Path]:
    a: list[Path] = []
    try:
        from . import config

        elle = config.metin("AgyExe").strip().strip('"')
        if elle:
            a.append(Path(elle))
    except Exception:
        pass
    ev = Path.home()
    if not _WINDOWS:
        a += _unix_adaylar("agy")
        a.append(ev / ".gemini" / "antigravity" / "bin" / "agy")
        a.append(ev / "Library" / "Application Support" / "Antigravity" / "bin" / "agy")
        return list(dict.fromkeys(a))
    for ad in ("agy.exe", "agy"):
        yol = shutil.which(ad)
        if yol:
            a.append(Path(yol))
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        a.append(Path(local_app) / "Programs" / "antigravity-cli" / "agy.exe")
    home = os.environ.get("USERPROFILE")
    if home:
        a.append(Path(home) / ".local" / "bin" / "agy.exe")
    return list(dict.fromkeys(a))


def _calistirilabilir_mi(aday: Path) -> bool:
    if not aday.is_file():
        return False
    return True if _WINDOWS else os.access(aday, os.X_OK)


def hermes_exe(yeniden: bool = False) -> Path:
    """Returns the path of the Hermes Agent CLI. Raises BulunamadiHatasi if not found."""
    global _hermes_onbellek, _hermes_denendi
    if yeniden:
        _hermes_onbellek, _hermes_denendi = None, False
    if _hermes_onbellek is not None:
        return _hermes_onbellek
    if _hermes_denendi:
        raise BulunamadiHatasi(_HERMES_MESAJ)

    _hermes_denendi = True
    for aday in _hermes_adaylar():
        if _calistirilabilir_mi(aday):
            log.bilgi(f"hermes found: {aday}")
            _hermes_onbellek = aday
            return aday
    raise BulunamadiHatasi(_HERMES_MESAJ)


_HERMES_MESAJ = (
    "Hermes Agent CLI not found.\n"
    "  Is Hermes installed?  In a terminal:  hermes --version\n"
    "  If it is installed but not found, put its full path in HermesExe:\n"
    "  Tools > Edit parameters > BaseApp/Preferences/Mod/KediCAD"
)


def agy_exe(yeniden: bool = False) -> Path:
    """Returns the path of the Antigravity CLI (agy). Raises BulunamadiHatasi if not found."""
    global _agy_onbellek, _agy_denendi
    if yeniden:
        _agy_onbellek, _agy_denendi = None, False
    if _agy_onbellek is not None:
        return _agy_onbellek
    if _agy_denendi:
        raise BulunamadiHatasi(_AGY_MESAJ)

    _agy_denendi = True
    for aday in _agy_adaylar():
        if _calistirilabilir_mi(aday):
            log.bilgi(f"agy found: {aday}")
            _agy_onbellek = aday
            return aday
    raise BulunamadiHatasi(_AGY_MESAJ)


_AGY_MESAJ = (
    "Antigravity CLI (agy) not found.\n"
    "  Is Antigravity CLI installed?  In a terminal:  agy --version\n"
    "  If it is installed but not found, put its full path in AgyExe:\n"
    "  Tools > Edit parameters > BaseApp/Preferences/Mod/KediCAD"
)


def surum() -> str:
    """Version text to show the user; an explanation if not found."""
    try:
        return _dogrula(claude_exe()) or "unknown"
    except BulunamadiHatasi:
        return "not found"


def hermes_surum() -> str:
    try:
        return _ilk_satir(_dogrula(hermes_exe())) or "unknown"
    except BulunamadiHatasi:
        return "not found"


def agy_surum() -> str:
    try:
        return _ilk_satir(_dogrula(agy_exe())) or "unknown"
    except BulunamadiHatasi:
        return "not found"


def saglayici_surum(saglayici: str | None = None) -> str:
    from . import config

    s = config.saglayici() if saglayici is None else saglayici
    if s == "codex":
        return "Codex CLI"
    if s == "hermes":
        return "Hermes " + hermes_surum()
    if s == "antigravity":
        return "Antigravity " + agy_surum()
    return "Claude " + surum()
