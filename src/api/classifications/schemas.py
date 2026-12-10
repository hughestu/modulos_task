from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from core.types import Outcome, RiskLevel

TEXT_MAX_LENGTH = 10_000

Text = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TEXT_MAX_LENGTH),
]


# --- Input ----------------------------------------------------------------------


class ClassificationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Text


# --- Responses ------------------------------------------------------------------


class Citation(BaseModel):
    """A verbatim quote from the Act and why it matters for this use case."""

    id: str
    # As it should be shown, e.g. "Annex III, point 4".
    provision: str
    # A key of `quote_types.json`, e.g. `binding_rule` or `recital`.
    quote_type: str
    quote_type_meaning: str
    binding: bool
    # The Act's own text, one line per paragraph or point.
    content: str
    why: str


class ClassificationResponse(BaseModel):
    id: int
    text: str
    risk: RiskLevel
    outcome: Outcome
    reason: str
    # True when a person should confirm the answer; `review_reasons` says why.
    needs_review: bool
    review_reasons: list[str]
    missing_information: list[str]
    # What decides first, recitals last.
    citations: list[Citation]
    model: str
    created_at: int
