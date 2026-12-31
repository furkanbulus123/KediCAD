# Architecture

KediCAD is a pure-Python FreeCAD 1.1 addon. The panel talks to the Claude Code
or Codex CLI; code the model writes runs inside the live FreeCAD document.

```
InitGui.py  ->  kedicad/ui/dock.py  ->  kedicad/conversation.py
                                         |-> kedicad/transport/   (Claude Code or Codex CLI)
                                         |-> kedicad/execution/   (run, verify, measure)
                                         '-> kedicad/context/     (document -> text)
```

**Layer rule:** only `kedicad/ui/` imports QtWidgets. `execution/` and
`context/` use only the FreeCAD API, so they are tested headless with
`freecadcmd`.

## Key decisions

- **One AI turn = one undo step.** `executor.py` wraps each code block in a
  persistent FreeCAD transaction; an exception aborts it, so the document is
  never half-modified.
- **Verify by measurement, not by looking.** After every run `dogrulama.py`
  checks the touched objects: valid topology, per-solid volume sign (catches
  inside-out solids that `isValid()` accepts), closed shells, mesh
  printability, and overlaps between parts. Screenshots are only used where
  measurement cannot answer.
- **Bounding boxes come from `kutu.py`.** `Shape.BoundBox` is wrong on curved
  faces (a 5.0 mm part read 6.8), so every size given to the model goes
  through `gercek_kutu()`.
- **Measurement helpers in the model's namespace** (`olcum.py`, `islem.py`,
  `kesif.py`): `cakisma_kontrol`, `olc`, `mesafe`, `saglik`, `simetri`,
  `kesif`, `mesh_onar`, `birlestir`... They wrap FreeCAD/OCC calls the model
  used to write by hand.
- **Honest reports.** A check that did not run is listed as NOT RUN, never
  counted as passed.
- **Your own edits are safe.** The panel's Undo refuses to undo a change that
  is not the AI's.
- **Backups.** Before the first AI change in a document a copy is saved to
  FreeCAD's user data folder, `KediCAD/backups/<document>/` (`yedekler.py`).
- **Time limit.** Code that runs longer than 5 minutes is stopped and rolled
  back (`execution/sure.py`), so an endless loop cannot freeze FreeCAD.

## Tests

`tests/test_*_fc.py` run headless:

```powershell
& "C:\Program Files\FreeCAD 1.1\bin\freecadcmd.exe" tests\test_dogrulama_fc.py
```

On macOS:

```sh
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd tests/test_dogrulama_fc.py
```

Each suite writes `tests/_son_<name>.txt` with a pass/fail summary.
