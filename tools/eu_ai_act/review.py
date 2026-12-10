"""Apply the relevance review to the agents' merged recital quotes.

Reads high_risk_recitals_raw.json (written by `quotes.py merge`) and writes:
    high_risk_recitals.json  the reviewed {"recital", "content"} pairs
    review_dropped.json      the quotes taken out, kept so nothing is lost

Trims and additions are cut from the recital text by phrases, so every quote stays
an exact piece of its recital.
"""

import json
from pathlib import Path

from quotes import Quote, read_quotes
from recitals import cut, load_recitals, utf8_stdout

HERE = Path(__file__).resolve().parent

# Prohibition mechanics, enforcement, procedure and GPAI systemic risk: none of these
# says which systems are high-risk.
DROP = {5, 7, 31, 32, 33, 38, 87, 95, 110, 124, 125, 156, 157, 159, 161, 165, 166}

# recital -> (start phrase, end phrase); `None` means the recital's start or end.
SPANS: dict[int, tuple[str | None, str | None]] = {
    49: (None, None),
    56: ("However, AI systems used in education", None),
    59: (
        None,
        "for the purpose of prevention, detection, investigation and prosecution "
        "of criminal offences.",
    ),
    60: (None, "with the exception of verification of travel documents."),
    63: (None, "to detect the emotional state of natural persons."),
    85: (None, "be components of other high-risk AI systems."),
    131: (None, "to be established and managed by the Commission."),
    132: (None, "irrespective of whether they qualify as high-risk or not."),
}


def main() -> None:
    utf8_stdout()
    texts = {r["recital"]: r["text"] for r in load_recitals()}
    quotes = {
        q["recital"]: q["content"]
        for q in read_quotes(HERE / "high_risk_recitals_raw.json")
    }
    dropped: list[Quote] = [
        {"recital": n, "content": quotes.pop(n)} for n in sorted(DROP)
    ]
    for n, (start, end) in SPANS.items():
        quotes[n] = cut(texts[n], start, end)
    kept: list[Quote] = [{"recital": n, "content": quotes[n]} for n in sorted(quotes)]
    for name, items in (
        ("high_risk_recitals.json", kept),
        ("review_dropped.json", dropped),
    ):
        (HERE / name).write_text(
            json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"kept {len(kept)}: {[q['recital'] for q in kept]}")
    print(f"dropped {len(dropped)}: {[q['recital'] for q in dropped]}")


if __name__ == "__main__":
    main()
