"""Read binding provisions of the EU AI Act out of the saved EUR-Lex page.

Used by `build_data.py`. `extract` returns the provisions that decide whether a use
case is high-risk, in the order of the Act. Content keeps the Act's own numbering
("1.", "(a)", "(12)") with one line per paragraph or point, and drops only the
Official Journal footnote markers.
"""

import html
import re
from html.parser import HTMLParser
from typing import TypedDict

from recitals import FOOTNOTE

# Only what decides whether a use case is high-risk: Article 6(1) to (3), Annexes I
# and III, and the Article 3 terms they turn on. Left out on purpose: Article 6(4) to
# (8) and Article 7 (documentation, guidelines, the Commission's powers to amend),
# roles and obligations (Articles 25 and 49) and application dates (Article 113).
DEFINITIONS = [1, 2, 12, 14, 34, 35, 36, 39, 40, 41, 45, 46, 52]

_HEADINGS = re.compile(r'<p[^>]*class="oj-(?:ti-art|sti-art)"[^>]*>.*?</p>', re.S)


class Provision(TypedDict):
    provision: str
    content: str


class _Renderer(HTMLParser):
    """One line per paragraph or table row; a row's label and text share a line."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = [""]
        self.join_next = False

    def _break(self) -> None:
        if self.lines[-1].strip():
            self.lines.append("")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "td":
            self.join_next = bool(self.lines[-1].strip())
        elif tag in ("p", "div", "table", "tr"):
            if tag == "p" and self.join_next:
                self.lines[-1] += " "
            else:
                self._break()
            self.join_next = False

    def handle_data(self, data: str) -> None:
        if data.strip():
            if self.join_next:
                self.lines[-1] += " "
                self.join_next = False
            self.lines[-1] += data

    def text(self) -> str:
        lines = (
            re.sub(r"\s+", " ", line.replace("\xa0", " ")).strip()
            for line in self.lines
        )
        return "\n".join(line for line in lines if line)


def render(fragment: str) -> str:
    r = _Renderer()
    r.feed(_HEADINGS.sub("", FOOTNOTE.sub("", fragment)))
    return r.text()


def _balanced(page: str, start: int, tag: str) -> str:
    """The `tag` element that opens at `start`, with everything nested inside it."""
    depth = 0
    for m in re.finditer(rf"<(/?){tag}\b[^>]*>", page[start:]):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return page[start : start + m.end()]
    raise ValueError(f"unclosed <{tag}> at {start}")


def by_id(page: str, element_id: str) -> str:
    """The `div` with this id, e.g. "art_6", "006.003" (Article 6(3)), "anx_III"."""
    i = page.index(f'id="{element_id}"')
    return _balanced(page, page.rindex("<div", 0, i), "div")


def labelled_table(section: str, label: str) -> str:
    """The table in `section` whose first cell is `label`, such as "(12)" or "3."."""
    i = section.index(f'<p class="oj-normal">{label}</p>')
    return _balanced(section, section.rindex("<table", 0, i), "table")


def extract(page: str) -> list[Provision]:
    out: list[Provision] = []

    def add(provision: str, fragment: str) -> None:
        out.append({"provision": provision, "content": render(fragment)})

    art3 = by_id(page, "art_3")
    for n in DEFINITIONS:
        add(f"Article 3({n})", labelled_table(art3, f"({n})"))
    for p in range(1, 4):
        add(f"Article 6({p})", by_id(page, f"006.{p:03d}"))

    annex1 = by_id(page, "anx_I")
    split = annex1.index("Section B.")
    # Section B carries on Section A's numbering: points 13 to 20.
    sections = (
        ("A", annex1[:split], range(1, 13)),
        ("B", annex1[split:], range(13, 21)),
    )
    for name, section, points in sections:
        for n in points:
            add(f"Annex I, Section {name}, point {n}", labelled_table(section, f"{n}."))

    annex3 = by_id(page, "anx_III")
    intro = re.search(
        r'<p class="oj-normal">High-risk AI systems pursuant to Article.*?</p>',
        annex3,
        re.S,
    )
    if intro is None:
        raise ValueError("Annex III introductory sentence not found")
    add("Annex III, introductory sentence", intro.group(0))
    for n in range(1, 9):
        add(f"Annex III, point {n}", labelled_table(annex3, f"{n}."))
    return out


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def missing_from_page(contents: dict[str, str], page: str) -> list[str]:
    """The keys whose text, whitespace aside, does not appear in the page's own text."""
    plain = html.unescape(re.sub(r"<[^>]+>", "", FOOTNOTE.sub("", page)))
    squashed = _squash(plain.replace("\xa0", " "))
    return [
        key
        for key, text in contents.items()
        if not text or _squash(text) not in squashed
    ]
