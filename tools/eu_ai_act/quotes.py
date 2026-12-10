"""Check and merge the high-risk quotes the subagents extracted from the recitals.

Each batch file in results/ is a JSON list of {"recital": n, "content": "..."}, where
content must be one exact, contiguous piece of that recital's text.

Usage:
    python quotes.py check results/batch_01.json  list problems, exit 1 if any
    python quotes.py merge                         check every batch, write the merge
"""

import json
import sys
from pathlib import Path
from typing import TypedDict, cast

from recitals import load_recitals, utf8_stdout

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
# `review.py` turns this into high_risk_recitals.json.
OUTPUT = HERE / "high_risk_recitals_raw.json"


class Quote(TypedDict):
    recital: int
    content: str


def read_quotes(path: Path) -> list[Quote]:
    return cast(list[Quote], json.loads(path.read_text(encoding="utf-8")))


def check(path: Path, texts: dict[int, str]) -> list[str]:
    try:
        items: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return [f"{path.name}: cannot read JSON: {e}"]
    if not isinstance(items, list):
        return [f"{path.name}: top level must be a list"]
    problems: list[str] = []
    seen: set[int] = set()
    for i, raw in enumerate(cast(list[object], items)):
        where = f"{path.name}[{i}]"
        if not isinstance(raw, dict):
            problems.append(f"{where}: must be an object")
            continue
        item = cast(dict[str, object], raw)
        if set(item) != {"recital", "content"}:
            problems.append(f"{where}: needs exactly the keys 'recital' and 'content'")
            continue
        n, content = item["recital"], item["content"]
        if not isinstance(n, int) or n not in texts:
            problems.append(f"{where}: no recital {n!r}")
            continue
        if n in seen:
            problems.append(f"{where}: recital {n} appears twice; use one string")
        elif not isinstance(content, str) or not content.strip():
            problems.append(f"{where}: content is empty")
        elif content != content.strip():
            problems.append(f"{where}: content has leading or trailing whitespace")
        elif content not in texts[n]:
            problems.append(f"{where}: content is not an exact piece of recital {n}")
        seen.add(n)
    return problems


def main(argv: list[str]) -> None:
    utf8_stdout()
    texts = {r["recital"]: r["text"] for r in load_recitals()}
    if argv[:1] == ["check"] and len(argv) == 2:
        problems = check(Path(argv[1]), texts)
        print("\n".join(problems) if problems else "OK: every quote is verbatim")
        sys.exit(1 if problems else 0)
    if argv[:1] == ["merge"]:
        files = sorted(RESULTS.glob("batch_*.json"))
        problems = [p for f in files for p in check(f, texts)]
        if problems:
            sys.exit("\n".join(problems))
        merged = sorted(
            (q for f in files for q in read_quotes(f)), key=lambda q: q["recital"]
        )
        OUTPUT.write_text(
            json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"{len(files)} batch files, {len(merged)} recitals kept -> {OUTPUT}")
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
