"""Check the eval cases offline, or run them against the classifier API and score it.

    python eval/run_eval.py check
        Every case is well formed, every id exists in data/, and every quote from the
        Act is verbatim. No LLM calls. Exit 1 on any problem.

    python eval/run_eval.py run [--url http://127.0.0.1:8000] [--only PREFIX]
        POST each case to /classifications, score the answers, print the metrics and
        write every answer to eval/results/<time>.json. Each call costs an LLM run
        and adds a row to the app's database.

Standard library only, so it runs with any Python 3.14, Poetry or not.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Literal, NotRequired, TypedDict, cast

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = HERE / "cases"
RESULTS = HERE / "results"
DATA = ROOT / "data"
RECITALS = ROOT / "tools" / "eu_ai_act" / "recitals.jsonl"
DATASETS = (
    "binding_definitions",
    "exclusions",
    "prohibited_practices",
    "relevant_recitals",
)

Outcome = Literal["high_risk", "not_high_risk", "prohibited", "out_of_scope"]
OUTCOMES = ("high_risk", "not_high_risk", "prohibited", "out_of_scope")
# Outcomes that bring obligations or a ban. Missing one is the costly error.
SEVERE = ("high_risk", "prohibited")
SOURCE_KINDS = ("recital", "provision", "commission_draft", "crafted")


class Expected(TypedDict):
    outcome: Outcome
    needs_review: bool | None
    acceptable_if_flagged: NotRequired[list[Outcome]]
    must_cite: NotRequired[list[str]]
    must_cite_any: NotRequired[list[str]]
    must_not_outcome: NotRequired[list[Outcome]]


class Source(TypedDict):
    kind: str
    recital: NotRequired[int]
    id: NotRequired[str]
    quote: NotRequired[str]
    section: NotRequired[str]


class Case(TypedDict):
    id: str
    use_case: str
    expected: Expected
    source: Source
    beyond_act: bool
    notes: str
    trap: NotRequired[str]


class Score(TypedDict):
    id: str
    group: str
    beyond_act: bool
    expected: Outcome
    outcome: str
    needs_review: bool
    exact: bool
    outcome_ok: bool
    review_ok: bool
    cite_ok: bool
    passed: bool
    missed_severe: bool
    cited: list[str]
    missing_citations: list[str]
    seconds: float
    error: str | None


def load_cases() -> dict[str, list[Case]]:
    return {
        path.stem: cast(list[Case], json.loads(path.read_text("utf-8")))
        for path in sorted(CASES.glob("*.json"))
    }


def load_contents() -> dict[str, str]:
    contents: dict[str, str] = {}
    for name in DATASETS:
        records = cast(
            list[dict[str, str]], json.loads((DATA / f"{name}.json").read_text("utf-8"))
        )
        contents.update({r["id"]: r["content"] for r in records})
    return contents


def load_recitals() -> dict[int, str]:
    rows = [
        cast(dict[str, object], json.loads(line))
        for line in RECITALS.read_text("utf-8").splitlines()
        if line.strip()
    ]
    return {cast(int, r["recital"]): cast(str, r["text"]) for r in rows}


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def case_problems(
    case: Case, contents: dict[str, str], recitals: dict[int, str]
) -> list[str]:
    cid = case.get("id", "?")
    missing = [
        f
        for f in ("id", "use_case", "expected", "source", "beyond_act", "notes")
        if f not in case
    ]
    if missing:
        return [f"{cid}: missing {', '.join(missing)}"]
    problems: list[str] = []
    exp = case["expected"]
    outcomes = [exp["outcome"], *exp.get("acceptable_if_flagged", [])]
    outcomes += exp.get("must_not_outcome", [])
    problems += [f"{cid}: unknown outcome {o}" for o in outcomes if o not in OUTCOMES]
    if "needs_review" not in exp:
        problems.append(f"{cid}: expected.needs_review missing (use null for either)")
    ids = exp.get("must_cite", []) + exp.get("must_cite_any", [])
    problems += [f"{cid}: unknown id {i}" for i in ids if i not in contents]
    problems += source_problems(cid, case["source"], contents, recitals)
    return problems


def source_problems(
    cid: str, source: Source, contents: dict[str, str], recitals: dict[int, str]
) -> list[str]:
    kind = source.get("kind")
    if kind not in SOURCE_KINDS:
        return [f"{cid}: unknown source kind {kind}"]
    quote = source.get("quote", "")
    if kind == "recital":
        text = recitals.get(source.get("recital", 0))
        if text is None:
            return [f"{cid}: no recital {source.get('recital')}"]
        if not quote or quote not in text:
            return [f"{cid}: quote is not verbatim in recital {source.get('recital')}"]
    if kind == "provision":
        content = contents.get(source.get("id", ""))
        if content is None:
            return [f"{cid}: unknown source id {source.get('id')}"]
        if not quote or squash(quote) not in squash(content):
            return [f"{cid}: quote is not verbatim in {source.get('id')}"]
    if kind == "commission_draft" and not source.get("section"):
        return [f"{cid}: commission_draft source needs a section"]
    return []


def check() -> None:
    contents, recitals = load_contents(), load_recitals()
    groups = load_cases()
    problems: list[str] = []
    seen: set[str] = set()
    for cases in groups.values():
        for case in cases:
            problems += case_problems(case, contents, recitals)
            if case.get("id") in seen:
                problems.append(f"duplicate case id {case.get('id')}")
            seen.add(case.get("id", "?"))
    if problems:
        sys.exit("\n".join(problems))
    sizes = ", ".join(f"{name} {len(cases)}" for name, cases in groups.items())
    print(f"OK: {len(seen)} cases ({sizes}); ids exist and quotes are verbatim")


def classify(url: str, text: str) -> dict[str, object]:
    request = urllib.request.Request(
        f"{url.rstrip('/')}/classifications",
        data=json.dumps({"text": text}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return cast(dict[str, object], json.loads(response.read()))


def score(case: Case, group: str, answer: dict[str, object], seconds: float) -> Score:
    exp = case["expected"]
    outcome = str(answer.get("outcome"))
    flagged = answer.get("needs_review") is True
    citations = cast(list[dict[str, object]], answer.get("citations", []))
    cited = [str(c.get("id")) for c in citations]
    exact = outcome == exp["outcome"]
    outcome_ok = exact or (flagged and outcome in exp.get("acceptable_if_flagged", []))
    outcome_ok = outcome_ok and outcome not in exp.get("must_not_outcome", [])
    review_ok = exp["needs_review"] is None or exp["needs_review"] == flagged
    missing = [i for i in exp.get("must_cite", []) if i not in cited]
    any_of = exp.get("must_cite_any", [])
    if any_of and not set(any_of) & set(cited):
        missing.append(" or ".join(any_of))
    return {
        "id": case["id"],
        "group": group,
        "beyond_act": case["beyond_act"],
        "expected": exp["outcome"],
        "outcome": outcome,
        "needs_review": flagged,
        "exact": exact,
        "outcome_ok": outcome_ok,
        "review_ok": review_ok,
        "cite_ok": not missing,
        "passed": outcome_ok and review_ok and not missing,
        "missed_severe": exp["outcome"] in SEVERE
        and outcome not in SEVERE
        and not flagged,
        "cited": cited,
        "missing_citations": missing,
        "seconds": round(seconds, 1),
        "error": None,
    }


def failed(case: Case, group: str, error: str) -> Score:
    return {
        "id": case["id"],
        "group": group,
        "beyond_act": case["beyond_act"],
        "expected": case["expected"]["outcome"],
        "outcome": "error",
        "needs_review": False,
        "exact": False,
        "outcome_ok": False,
        "review_ok": False,
        "cite_ok": False,
        "passed": False,
        "missed_severe": False,
        "cited": [],
        "missing_citations": [],
        "seconds": 0.0,
        "error": error,
    }


def rate(scores: list[Score], key: Literal["passed", "exact", "cite_ok"]) -> str:
    if not scores:
        return "-"
    return f"{sum(s[key] for s in scores)}/{len(scores)}"


def report(scores: list[Score]) -> None:
    for s in scores:
        mark = "PASS" if s["passed"] else "FAIL"
        detail = s["error"] or (
            f"{s['outcome']}{' (flagged)' if s['needs_review'] else ''}"
            f"; expected {s['expected']}"
            + (
                f"; missing {', '.join(s['missing_citations'])}"
                if s["cite_ok"] is False and s["missing_citations"]
                else ""
            )
        )
        print(f"{mark}  {s['id']}: {detail}")
    print()
    for group in sorted({s["group"] for s in scores}):
        rows = [s for s in scores if s["group"] == group]
        print(f"{group:<18} passed {rate(rows, 'passed'):>7}")
    within = [s for s in scores if not s["beyond_act"]]
    severe = [s for s in scores if s["expected"] in SEVERE]
    print(f"{'within the Act':<18} passed {rate(within, 'passed'):>7}")
    print(f"{'exact outcome':<18} {rate(scores, 'exact'):>14}")
    print(f"{'citations found':<18} {rate(scores, 'cite_ok'):>14}")
    missed = sum(s["missed_severe"] for s in severe)
    print(f"{'missed high-risk':<18} {missed:>8}/{len(severe)}  (unflagged)")
    flagged = sum(s["needs_review"] for s in scores)
    print(f"{'flagged for review':<18} {flagged:>8}/{len(scores)}")
    errors = sum(s["error"] is not None for s in scores)
    print(f"{'errors':<18} {errors:>8}/{len(scores)}")


def run(url: str, only: str | None) -> None:
    scores: list[Score] = []
    for group, cases in load_cases().items():
        for case in cases:
            if only and not case["id"].startswith(only):
                continue
            started = time.monotonic()
            try:
                answer = classify(url, case["use_case"])
            except (urllib.error.URLError, TimeoutError, ValueError) as exc:
                scores.append(failed(case, group, f"{type(exc).__name__}: {exc}"))
                continue
            scores.append(score(case, group, answer, time.monotonic() - started))
            print(f"... {case['id']}", file=sys.stderr)
    report(scores)
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(scores, indent=2) + "\n", "utf-8")
    print(f"\nwrote {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description="High-risk eval cases.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="validate the cases offline")
    runner = commands.add_parser("run", help="score the running API")
    runner.add_argument("--url", default="http://127.0.0.1:8000")
    runner.add_argument("--only", help="run only case ids starting with this")
    args = parser.parse_args()
    if args.command == "check":
        check()
    else:
        run(cast(str, args.url), cast(str | None, args.only))


if __name__ == "__main__":
    main()
