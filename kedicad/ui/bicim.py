"""Draws the AI's Markdown (tables, bold, lists) in a chat label.

Qt's own Markdown reader does the work, but it must not eat characters: given
the raw text it turned "2*3*4" into "234" and dropped the backslash from
"C:\\Users\\.claude" (measured, Qt 6.8.3). So only bold, tables, bullets and
code are let through; everything else is escaped and shown as it was written.
"""

from __future__ import annotations

import re

from PySide import QtGui

# A code block (maybe still open) or `code`: never touched.
_KOD = re.compile(r"(^```.*?(?:^```[^\S\n]*$|\Z)|(?<!`)`[^`\n]+`(?!`))",
                  re.DOTALL | re.MULTILINE)
_KACIS = re.compile(
    r"\\(?!\|)|[\[~<&_@+]|:(?=//)|(?<=www)\."  # links, HTML, strike, _names_
    r"|(?<=[\w)\]])(?<!\*)\*(?=[\w(\[])"       # 2*3
    r"|(?<=\d)[.)](?=\s)")                     # "3." - Qt would renumber lists
_AYRAC = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?\s*$")


def hazirla(metin: str) -> str:
    parcalar = _KOD.split(metin or "")
    for i in range(0, len(parcalar), 2):
        parcalar[i] = _KACIS.sub(r"\\\g<0>", parcalar[i])
    satirlar: list[str] = []
    kodda = False
    for s in "".join(parcalar).split("\n"):
        if s.startswith("```"):
            kodda = not kodda
        elif not kodda:
            if (_AYRAC.match(s) and len(satirlar) > 1 and satirlar[-2].strip()):
                satirlar.insert(-1, "")        # a table needs an empty line above
            s += "  "                          # keep the line break
        satirlar.append(s)
    return "\n".join(satirlar)


def ciz(belge: QtGui.QTextDocument, metin: str) -> None:
    belge.setIndentWidth(16)
    belge.setMarkdown(hazirla(metin),
                      QtGui.QTextDocument.MarkdownDialectGitHub)
    # Long lines of a code block must wrap too: the panel cannot scroll right.
    imlec = QtGui.QTextCursor(belge)
    b = belge.begin()
    while b.isValid():
        f = b.blockFormat()
        if f.nonBreakableLines():
            f.setNonBreakableLines(False)
            imlec.setPosition(b.position())
            imlec.setBlockFormat(f)
        b = b.next()
