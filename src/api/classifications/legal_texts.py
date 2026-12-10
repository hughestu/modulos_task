"""The EU AI Act texts the classifier cites, loaded once from `data/`.

`tools/eu_ai_act/build_data.py` builds the files; every `content` is verbatim from
Regulation (EU) 2024/1689. A missing file or a broken id fails on startup.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from pydantic import BaseModel, TypeAdapter, ValidationError

from config import cfg

DATASETS = (
    "binding_definitions",
    "exclusions",
    "prohibited_practices",
    "relevant_recitals",
)
# Always in the system prompt: every classification needs them.
CORE_IDS = ("ART6-1", "ART6-2", "ART6-3", "ANX3-INTRO")
# How citations are ordered: what decides first, recitals last.
QUOTE_TYPE_ORDER = (
    "binding_prohibition",
    "binding_rule",
    "binding_exclusion",
    "binding_override",
    "binding_definition",
    "recital_exclusion",
    "recital",
)


class Provision(BaseModel):
    """One quote from the Act. Field meanings are in `quote_types.json`."""

    id: str
    provision: str
    quote_type: str
    effect: str
    applies_to: list[str]
    parent: str | None
    content: str


class QuoteType(BaseModel):
    binding: bool
    can_decide_alone: bool
    meaning: str


class Glossary(BaseModel):
    """`quote_types.json`: what each `quote_type` and `effect` means."""

    quote_types: dict[str, QuoteType]
    effects: dict[str, str]
    fields: dict[str, str]


class LegalTextError(Exception):
    """The data in `data/` is missing or inconsistent."""


class LegalTexts:
    def __init__(self, provisions: list[Provision], glossary: Glossary) -> None:
        self.by_id = {p.id: p for p in provisions}
        self.glossary = glossary
        problems = _problems(provisions, self.by_id, glossary)
        if problems:
            raise LegalTextError("; ".join(problems))

    def get(self, id_: str) -> Provision | None:
        return self.by_id.get(id_)

    def quote_type(self, provision: Provision) -> QuoteType:
        return self.glossary.quote_types[provision.quote_type]

    def related(
        self, id_: str, quote_types: list[str] | None = None
    ) -> list[Provision]:
        """Its parent, its clauses, and what defines, explains or excludes from it."""
        found = [
            p for p in self.by_id.values() if id_ in p.applies_to or p.parent == id_
        ]
        own = self.by_id.get(id_)
        if own and own.parent:
            found.insert(0, self.by_id[own.parent])
        if quote_types:
            found = [p for p in found if p.quote_type in quote_types]
        return sorted(found, key=lambda p: not self.quote_type(p).binding)

    def search(self, query: str) -> list[Provision]:
        """Records containing the query's words (3+ letters), most hits first."""
        words = {w for w in re.findall(r"\w+", query.lower()) if len(w) >= 3}
        scored: list[tuple[int, Provision]] = []
        for p in self.by_id.values():
            text = f"{p.provision} {p.content}".lower()
            score = sum(text.count(w) for w in words)
            if score:
                scored.append((score, p))
        scored.sort(key=lambda pair: -pair[0])
        return [p for _, p in scored]

    def ordered(self, ids: list[str]) -> list[str]:
        """`ids` with what decides first and recitals last, otherwise as given."""
        return sorted(
            ids, key=lambda i: QUOTE_TYPE_ORDER.index(self.by_id[i].quote_type)
        )


def _problems(
    provisions: list[Provision], by_id: dict[str, Provision], glossary: Glossary
) -> list[str]:
    problems: list[str] = []
    if len(by_id) != len(provisions):
        problems.append("duplicate ids")
    known = set(by_id) | {"ALL"}
    for p in provisions:
        refs = p.applies_to + ([p.parent] if p.parent else [])
        problems += [f"{p.id} refers to unknown {r}" for r in refs if r not in known]
        if (
            p.quote_type not in glossary.quote_types
            or p.quote_type not in QUOTE_TYPE_ORDER
        ):
            problems.append(f"{p.id} has undefined quote_type {p.quote_type}")
        if p.effect not in glossary.effects:
            problems.append(f"{p.id} has undefined effect {p.effect}")
    problems += [f"core provision {i} missing" for i in CORE_IDS if i not in by_id]
    return problems


def load_legal_texts(folder: Path) -> LegalTexts:
    provisions: list[Provision] = []
    records = TypeAdapter(list[Provision])
    try:
        for name in DATASETS:
            provisions += records.validate_json((folder / f"{name}.json").read_bytes())
        glossary = Glossary.model_validate_json(
            (folder / "quote_types.json").read_bytes()
        )
    except (OSError, ValidationError) as exc:
        raise LegalTextError(f"cannot load the Act from {folder}: {exc}") from exc
    return LegalTexts(provisions, glossary)


@lru_cache
def get_legal_texts() -> LegalTexts:
    """The texts for the process, loaded on first use (and at startup)."""
    return load_legal_texts(cfg.LEGAL_DATA_DIR)


LegalTextsDep = Annotated[LegalTexts, Depends(get_legal_texts)]
