"""Build the datasets the high-risk classifier reads, on one schema, into data/.

    binding_definitions.json   Article 6(1)-(3), Annexes I and III, Article 3 terms
    relevant_recitals.json     the reviewed recitals (from high_risk_recitals.json)
    exclusions.json            what takes a use case out of scope or out of high-risk
    prohibited_practices.json  Article 5(1)(a)-(h)
    quote_types.json           what each quote_type and effect means (copied as is)

Every record is a `Record`. Every content is checked against the saved page (whitespace
aside), and recital quotes are checked as exact pieces of their recital. The build
fails rather than write a quote it cannot find.

Usage:
    python build_data.py
"""

import json
import sys
from pathlib import Path
from typing import NamedTuple, TypedDict, cast

from binding import (
    DEFINITIONS,
    by_id,
    extract,
    labelled_table,
    missing_from_page,
    render,
)
from quotes import read_quotes
from recitals import SOURCE, cut, load_recitals, utf8_stdout

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "data"
QUOTE_TYPES = HERE / "quote_types.json"

ANX3 = [f"ANX3-{n}" for n in range(1, 9)]


class Record(TypedDict):
    id: str
    provision: str
    quote_type: str
    effect: str
    applies_to: list[str]
    parent: str | None
    content: str


class CarveOut(NamedTuple):
    """A clause cut from a provision already in the data, by start and end phrase."""

    id: str
    provision: str
    parent: str
    applies_to: list[str]
    effect: str
    start: str
    end: str | None


# Which rule each Article 3 term feeds.
DEFINITION_USES = {
    1: ["ART6-1", "ART6-2"],
    2: ["ART6-3"],
    12: ANX3,
    14: ["ART6-1", "ANX3-2"],
    34: ["ANX3-1"],
    35: ["ANX3-1"],
    36: ["ANX3-1"],
    39: ["ANX3-1"],
    40: ["ANX3-1"],
    41: ["ANX3-1"],
    45: ["ANX3-6"],
    46: ["ANX3-6"],
    52: ["ART6-3"],
}

# Which binding provision each kept recital explains.
RECITAL_USES = {
    14: ["ART3-34"],
    15: ["ART3-35", "ART3-36"],
    16: ["ART3-40"],
    17: ["ART3-41"],
    18: ["ART3-39"],
    42: ["ART5-1D", "ANX3-6"],
    44: ["ART5-1F", "ANX3-1"],
    46: ["ART6-1", "ART6-2"],
    47: ["ART6-1"],
    48: ["ART6-2", "ART6-3"],
    49: ["ART6-1"],
    50: ["ART6-1"],
    51: ["ART6-1"],
    52: ["ART6-2"],
    53: ["ART6-3"],
    54: ["ANX3-1"],
    55: ["ANX3-2"],
    56: ["ANX3-3"],
    57: ["ANX3-4"],
    58: ["ANX3-5"],
    59: ["ANX3-6"],
    60: ["ANX3-7"],
    61: ["ANX3-8"],
    62: ["ANX3-8"],
    131: ["ART6-3"],
}

# The Annex III point each prohibition borders: banned there, possibly high-risk here.
PROHIBITION_BORDERS = {
    "d": ["ANX3-6"],
    "f": ["ANX3-1"],
    "g": ["ANX3-1"],
    "h": ["ANX3-1", "ANX3-6"],
}

# Article 2 paragraphs that take a system or activity outside the Act.
SCOPE_EXCLUSIONS = {
    3: "out_of_scope",  # outside Union law; military, defence, national security
    4: "out_of_scope",  # third-country authorities under international cooperation
    6: "out_of_scope",  # developed solely for scientific research and development
    8: "out_of_scope",  # research, testing, development before market
    10: "out_of_scope",  # purely personal non-professional use
    12: "no_exit_for_high_risk",  # open source, except high-risk or prohibited
}

BINDING_CARVE_OUTS = [
    CarveOut(
        "X-ART6-3",
        "Article 6(3), first and second subparagraphs",
        "ART6-3",
        ANX3,
        "not_high_risk",
        "3. By derogation from paragraph 2",
        "for the purposes of the use cases listed in Annex III.",
    ),
    CarveOut(
        "X-ART6-3-PROFILING",
        "Article 6(3), third subparagraph",
        "ART6-3",
        ANX3,
        "stays_high_risk",
        "Notwithstanding the first subparagraph",
        None,
    ),
    CarveOut(
        "X-ART3-40",
        "Article 3(40)",
        "ART3-40",
        ["ANX3-1"],
        "not_high_risk",
        "unless it is ancillary to another commercial service",
        "for objective technical reasons",
    ),
    CarveOut(
        "X-ANX3-1A",
        "Annex III, point 1(a), second subparagraph",
        "ANX3-1",
        ["ANX3-1"],
        "not_high_risk",
        "This shall not include AI systems intended to be used for biometric",
        "he or she claims to be",
    ),
    CarveOut(
        "X-ANX3-5B",
        "Annex III, point 5(b)",
        "ANX3-5",
        ["ANX3-5"],
        "not_high_risk",
        "with the exception of AI systems used for the purpose of detecting",
        "detecting financial fraud",
    ),
    CarveOut(
        "X-ANX3-7D",
        "Annex III, point 7(d)",
        "ANX3-7",
        ["ANX3-7"],
        "not_high_risk",
        "with the exception of the verification of travel documents",
        None,
    ),
    CarveOut(
        "X-ANX3-8B",
        "Annex III, point 8(b), second sentence",
        "ANX3-8",
        ["ANX3-8"],
        "not_high_risk",
        "This does not include AI systems to the output of which",
        None,
    ),
]

# Carve-outs that only the recitals state, cut from the full recital text.
RECITAL_CARVE_OUTS = [
    CarveOut(
        "X-RCT-16",
        "Recital 16",
        "RCT-16",
        ["ART3-40", "ANX3-1"],
        "not_high_risk",
        "This does not include biometric categorisation systems that are a purely "
        "ancillary feature",
        None,
    ),
    CarveOut(
        "X-RCT-18",
        "Recital 18",
        "RCT-18",
        ["ART3-39", "ANX3-1"],
        "not_high_risk",
        "It does not include physical states",
        "unless they are used for identifying or inferring emotions.",
    ),
    CarveOut(
        "X-RCT-54",
        "Recital 54",
        "RCT-54",
        ["ANX3-1"],
        "not_high_risk",
        "Biometric systems which are intended to be used solely for the purpose of "
        "enabling cybersecurity",
        None,
    ),
    CarveOut(
        "X-RCT-55",
        "Recital 55",
        "RCT-55",
        ["ANX3-2"],
        "not_high_risk",
        "Components intended to be used solely for cybersecurity purposes",
        "should not qualify as safety components.",
    ),
    CarveOut(
        "X-RCT-58",
        "Recital 58",
        "RCT-58",
        ["ANX3-5"],
        "not_high_risk",
        "However, AI systems provided for by Union law for the purpose of detecting",
        "should not be considered to be high-risk under this Regulation.",
    ),
    CarveOut(
        "X-RCT-59",
        "Recital 59",
        "RCT-59",
        ["ANX3-6"],
        "not_high_risk",
        "AI systems specifically intended to be used for administrative proceedings by "
        "tax and customs authorities",
        "should not be classified as high-risk AI systems used by law enforcement "
        "authorities for the purpose of prevention, detection, investigation and "
        "prosecution of criminal offences.",
    ),
    CarveOut(
        "X-RCT-61",
        "Recital 61",
        "RCT-61",
        ["ANX3-8"],
        "not_high_risk",
        "The classification of AI systems as high-risk should not, however, extend to",
        None,
    ),
]


def record(
    id_: str,
    provision: str,
    quote_type: str,
    effect: str,
    content: str,
    applies_to: list[str] | None = None,
    parent: str | None = None,
) -> Record:
    return {
        "id": id_,
        "provision": provision,
        "quote_type": quote_type,
        "effect": effect,
        "applies_to": applies_to or [],
        "parent": parent,
        "content": content,
    }


def provision_id(provision: str) -> str:
    """'Article 3(12)' -> 'ART3-12', 'Annex I, Section B, point 13' -> 'ANX1-13'."""
    if provision.startswith("Article"):
        number, paragraph = provision.removeprefix("Article ").rstrip(")").split("(")
        return f"ART{number}-{paragraph}"
    if provision.startswith("Annex III"):
        if "introductory" in provision:
            return "ANX3-INTRO"
        return "ANX3-" + provision.rsplit(" ", 1)[1]
    return "ANX1-" + provision.rsplit(" ", 1)[1]


def build_binding(page: str) -> list[Record]:
    out: list[Record] = []
    for p in extract(page):
        pid, name, text = provision_id(p["provision"]), p["provision"], p["content"]
        if pid.startswith("ART3-"):
            uses = DEFINITION_USES[int(pid.split("-")[1])]
            out.append(
                record(pid, name, "binding_definition", "defines_term", text, uses)
            )
        elif pid.startswith("ANX1-"):
            out.append(
                record(pid, name, "binding_rule", "product_law_list", text, ["ART6-1"])
            )
        elif pid == "ART6-3":
            out.append(
                record(pid, name, "binding_rule", "conditional_exception", text, ANX3)
            )
        elif pid in ("ART6-1", "ART6-2"):
            out.append(record(pid, name, "binding_rule", "high_risk", text))
        else:  # Annex III
            out.append(record(pid, name, "binding_rule", "high_risk", text, ["ART6-2"]))
    return out


def build_recitals() -> list[Record]:
    return [
        record(
            f"RCT-{q['recital']}",
            f"Recital {q['recital']}",
            "recital",
            "interprets",
            q["content"],
            RECITAL_USES.get(q["recital"], []),
        )
        for q in read_quotes(HERE / "high_risk_recitals.json")
    ]


def build_exclusions(
    page: str, binding: list[Record], texts: dict[int, str]
) -> list[Record]:
    out = [
        record(
            f"ART2-{p}",
            f"Article 2({p})",
            "binding_exclusion",
            effect,
            render(by_id(page, f"002.{p:03d}")),
            ["ALL"],
        )
        for p, effect in SCOPE_EXCLUSIONS.items()
    ]
    parents = {r["id"]: r["content"] for r in binding}
    for c in BINDING_CARVE_OUTS:
        quote_type = (
            "binding_override" if c.effect == "stays_high_risk" else "binding_exclusion"
        )
        text = cut(parents[c.parent], c.start, c.end)
        out.append(
            record(
                c.id, c.provision, quote_type, c.effect, text, c.applies_to, c.parent
            )
        )
    for c in RECITAL_CARVE_OUTS:
        text = cut(texts[int(c.parent.split("-")[1])], c.start, c.end)
        out.append(
            record(
                c.id,
                c.provision,
                "recital_exclusion",
                c.effect,
                text,
                c.applies_to,
                c.parent,
            )
        )
    return out


def build_prohibited(page: str) -> list[Record]:
    paragraph = by_id(page, "005.001")
    return [
        record(
            f"ART5-1{p.upper()}",
            f"Article 5(1)({p})",
            "binding_prohibition",
            "prohibited",
            render(labelled_table(paragraph, f"({p})")),
            PROHIBITION_BORDERS.get(p, []),
        )
        for p in "abcdefgh"
    ]


def verify(
    datasets: dict[str, list[Record]],
    page: str,
    texts: dict[int, str],
    types: dict[str, dict[str, object]],
) -> list[str]:
    records = [r for rows in datasets.values() for r in rows]
    contents = {r["id"]: r["content"] for r in records}
    problems = [f"{i}: not in the page" for i in missing_from_page(contents, page)]
    for r in records:
        if r["quote_type"].startswith("recital"):
            n = int(r["provision"].split()[1])
            if r["content"] not in texts[n]:
                problems.append(f"{r['id']}: not an exact piece of recital {n}")
    ids = [r["id"] for r in records]
    problems += [f"duplicate id {i}" for i in sorted(set(ids)) if ids.count(i) > 1]
    known = set(ids) | {"ALL"}
    for r in records:
        refs = r["applies_to"] + ([r["parent"]] if r["parent"] else [])
        problems += [f"{r['id']}: unknown id {ref}" for ref in refs if ref not in known]
        if r["quote_type"] not in types["quote_types"]:
            problems.append(f"{r['id']}: undefined quote_type {r['quote_type']}")
        if r["effect"] not in types["effects"]:
            problems.append(f"{r['id']}: undefined effect {r['effect']}")
    return problems


def main() -> None:
    utf8_stdout()
    page = SOURCE.read_text(encoding="utf-8")
    texts = {r["recital"]: r["text"] for r in load_recitals()}
    types = cast(
        dict[str, dict[str, object]], json.loads(QUOTE_TYPES.read_text("utf-8"))
    )
    binding = build_binding(page)
    if len([r for r in binding if r["effect"] == "defines_term"]) != len(DEFINITIONS):
        sys.exit("build failed: an Article 3 definition is missing")
    datasets = {
        "binding_definitions": binding,
        "relevant_recitals": build_recitals(),
        "exclusions": build_exclusions(page, binding, texts),
        "prohibited_practices": build_prohibited(page),
    }
    problems = verify(datasets, page, texts, types)
    if problems:
        sys.exit("build failed:\n" + "\n".join(problems))
    OUT.mkdir(exist_ok=True)
    for name, rows in datasets.items():
        (OUT / f"{name}.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"{name}: {len(rows)} records")
    (OUT / QUOTE_TYPES.name).write_text(QUOTE_TYPES.read_text("utf-8"), "utf-8")
    print(f"all quotes verified against {SOURCE.name}; wrote {OUT}")


if __name__ == "__main__":
    main()
