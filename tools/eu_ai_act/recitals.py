"""Read the recitals of the EU AI Act (Regulation (EU) 2024/1689) from the saved page.

The page marks each recital as `<div class="eli-subdivision" id="rct_N">` holding a
two-cell table: the number "(N)" on the left, the text on the right. Footnote markers
such as "(5)" link to the Official Journal notes and are dropped.

Usage:
    python recitals.py count             number of recitals found
    python recitals.py get 47            print recital 47
    python recitals.py iter [FROM] [TO]  print recitals in order, one block each
    python recitals.py export            write recitals/rct_NNN.txt, recitals.jsonl
"""

import html
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import TypedDict

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source" / "eu_ai_act.fmx.xml.html"
END_MARKER = "HAVE ADOPTED THIS REGULATION"

FOOTNOTE = re.compile(r'<a [^>]*>\(<span class="oj-super oj-note-tag">\d+</span>\)</a>')
_ANCHOR = re.compile(r'<div class="eli-subdivision" id="rct_(\d+)">')
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_PARA = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
_TAG = re.compile(r"<[^>]+>")


class Recital(TypedDict):
    recital: int
    text: str


def utf8_stdout() -> None:
    """Let Windows consoles print the Act's curly quotes."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")


def cut(text: str, start: str | None, end: str | None) -> str:
    """The piece of `text` from `start` through the end of `end`.

    `None` means the start or the end of `text`. Each phrase given must occur exactly
    once, so the piece is unambiguous and stays verbatim.
    """
    for phrase in (start, end):
        if phrase is not None and text.count(phrase) != 1:
            raise ValueError(f"phrase must occur exactly once: {phrase!r}")
    i = 0 if start is None else text.index(start)
    j = len(text) if end is None else text.index(end, i) + len(end)
    return text[i:j]


def _clean(fragment: str) -> str:
    text = html.unescape(_TAG.sub("", fragment)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def load_recitals(source: Path = SOURCE) -> list[Recital]:
    page = source.read_text(encoding="utf-8")
    end = page.find(END_MARKER)
    if end < 0:
        raise ValueError(f"'{END_MARKER}' not found: is this the full Act?")
    anchors = [m for m in _ANCHOR.finditer(page) if m.start() < end]
    recitals: list[Recital] = []
    for i, m in enumerate(anchors):
        stop = anchors[i + 1].start() if i + 1 < len(anchors) else end
        cells: list[str] = _CELL.findall(FOOTNOTE.sub("", page[m.end() : stop]))
        number, body = _clean(cells[0]), cells[1:]
        n = int(m.group(1))
        if number != f"({n})":
            raise ValueError(f"rct_{n}: number cell reads {number!r}")
        paras = [_clean(p) for cell in body for p in _PARA.findall(cell)]
        recitals.append({"recital": n, "text": "\n\n".join(p for p in paras if p)})
    return recitals


def iter_recitals(start: int = 1, stop: int | None = None) -> Iterator[Recital]:
    for r in load_recitals():
        if r["recital"] >= start and (stop is None or r["recital"] <= stop):
            yield r


def _export() -> None:
    out = HERE / "recitals"
    out.mkdir(exist_ok=True)
    recitals = load_recitals()
    with open(HERE / "recitals.jsonl", "w", encoding="utf-8") as f:
        for r in recitals:
            (out / f"rct_{r['recital']:03d}.txt").write_text(
                f"Recital ({r['recital']})\n\n{r['text']}\n", encoding="utf-8"
            )
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(recitals)} recitals to {out} and recitals.jsonl")


def main(argv: list[str]) -> None:
    utf8_stdout()
    cmd = argv[0] if argv else "count"
    if cmd == "count":
        print(len(load_recitals()))
    elif cmd == "get":
        n = int(argv[1])
        print(next(r["text"] for r in load_recitals() if r["recital"] == n))
    elif cmd == "iter":
        start = int(argv[1]) if len(argv) > 1 else 1
        stop = int(argv[2]) if len(argv) > 2 else None
        for r in iter_recitals(start, stop):
            print(f"=== Recital ({r['recital']}) ===\n{r['text']}\n")
    elif cmd == "export":
        _export()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
