"""The agent's lookup tools over `LegalTexts`. No LLM or network calls here.

Each tool's argument model is bound to the chat model as a tool schema (the
model's `title` is the tool name). `run_tool` answers one call with JSON.
"""

import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from api.classifications.legal_texts import LegalTexts, Provision

MAX_IDS = 10
MAX_RELATED = 15
MAX_SEARCH = 8
SNIPPET = 200


class GetProvisions(BaseModel):
    """Full records (verbatim content, quote_type, effect, links) for given ids."""

    model_config = ConfigDict(title="get_provisions")

    ids: list[str] = Field(description=f"1 to {MAX_IDS} ids.")


class GetRelated(BaseModel):
    """Records linked to one id: the definitions, exclusions, overrides and
    recitals that apply to it, its parent, and the clauses cut from it."""

    model_config = ConfigDict(title="get_related")

    id: str
    quote_types: list[str] | None = Field(
        description="Only these quote types, e.g. ['recital']; null for all."
    )


class SearchProvisions(BaseModel):
    """Keyword search over every record, for when the index is not enough."""

    model_config = ConfigDict(title="search_provisions")

    query: str = Field(description="3 to 100 characters of keywords.")
    limit: int | None = Field(description=f"1 to {MAX_SEARCH}; null for 5.")


LOOKUP_TOOLS: tuple[type[BaseModel], ...] = (
    GetProvisions,
    GetRelated,
    SearchProvisions,
)


def tool_name(tool: type[BaseModel]) -> str:
    return str(tool.model_config.get("title"))


def _summary(p: Provision) -> dict[str, str]:
    return {
        "id": p.id,
        "provision": p.provision,
        "quote_type": p.quote_type,
        "snippet": p.content[:SNIPPET],
    }


def _answer(name: str, raw: dict[str, object], texts: LegalTexts) -> object:
    if name == "get_provisions":
        ids = GetProvisions.model_validate(raw).ids
        if not 1 <= len(ids) <= MAX_IDS:
            return {"error": f"Give 1 to {MAX_IDS} ids."}
        return {
            "records": [texts.by_id[i].model_dump() for i in ids if i in texts.by_id],
            "unknown": [i for i in ids if i not in texts.by_id],
        }
    if name == "get_related":
        args = GetRelated.model_validate(raw)
        if args.id not in texts.by_id:
            return {"error": f"Unknown id {args.id}."}
        found = texts.related(args.id, args.quote_types)
        return {
            "records": [p.model_dump() for p in found[:MAX_RELATED]],
            "truncated": len(found) > MAX_RELATED,
        }
    if name == "search_provisions":
        args = SearchProvisions.model_validate(raw)
        if not 3 <= len(args.query) <= 100:
            return {"error": "The query must be 3 to 100 characters."}
        limit = min(max(args.limit or 5, 1), MAX_SEARCH)
        return {"results": [_summary(p) for p in texts.search(args.query)[:limit]]}
    return {"error": f"Unknown tool {name}."}


def run_tool(
    name: str, raw: dict[str, object], texts: LegalTexts, calls_remaining: int
) -> str:
    """Answer one lookup as JSON. Bad arguments come back as an error, not raised."""
    try:
        answer = _answer(name, raw, texts)
    except ValidationError as exc:
        answer = {"error": f"Invalid arguments: {exc.errors(include_url=False)}"}
    return json.dumps(
        {"result": answer, "calls_remaining": calls_remaining}, ensure_ascii=False
    )
