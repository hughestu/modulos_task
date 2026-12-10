"""What the agent submits (`Findings`) and what a run produced (`Assessment`).

`Findings` is the argument schema of the `submit_classification` tool. The agent
states facts and which provisions apply, by id only; `decision.decide` turns that
into an outcome, and the app supplies every quoted text from `data/`.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from core.types import Outcome


class CitedProvision(BaseModel):
    id: str = Field(description="Id from the index or a tool result.")
    why: str = Field(
        description="One sentence linking a fact in the use case to this provision."
    )


class AnnexIIIMatch(BaseModel):
    id: str = Field(description="The Annex III point, ANX3-1 to ANX3-8.")
    sub_point: str | None = Field(
        description="The sub-point letter, e.g. 'a', or null if the point has none."
    )
    carve_out: str | None = Field(
        description="Id of an exclusion (X-...) that removes this use from the "
        "point, or null if none applies."
    )


class Findings(BaseModel):
    """Submit the classification. Call exactly once, last."""

    model_config = ConfigDict(title="submit_classification")

    is_ai_system: bool | None = Field(
        description="Is this an AI system within Article 3(1)? null if unclear."
    )
    enough_information: bool = Field(
        description="False if a fact that would change the outcome is missing."
    )
    missing_information: list[str] = Field(
        description="Facts that would change the answer and are not in the use case."
    )
    out_of_scope_by: list[str] = Field(
        description="Article 2 exclusions (ART2-...) that clearly apply. Never ART2-12."
    )
    prohibited_by: list[str] = Field(
        description="Article 5(1) points (ART5-1A to ART5-1H) that apply."
    )
    annex_i_laws: list[str] = Field(
        description="Annex I laws (ANX1-...) covering the product the system is in "
        "or is."
    )
    safety_component_or_product: bool | None = Field(
        description="Annex I route: is the system a safety component of that "
        "product, or the product itself? null if unknown or no Annex I law."
    )
    third_party_conformity_assessment: bool | None = Field(
        description="Annex I route: must the product undergo a third-party "
        "conformity assessment under that law? null if unknown."
    )
    annex_iii: list[AnnexIIIMatch] = Field(
        description="Every Annex III point and sub-point the use falls under."
    )
    article_6_3_conditions: list[Literal["a", "b", "c", "d"]] = Field(
        description="Article 6(3) conditions that hold. Empty if none, or if no "
        "Annex III point matches."
    )
    significant_risk_of_harm: bool | None = Field(
        description="Article 6(3): does the system pose a significant risk of harm "
        "to health, safety or fundamental rights? null if unknown or not relevant."
    )
    profiles_natural_persons: bool | None = Field(
        description="Does the system profile natural persons (Article 3(52))? "
        "null if unknown."
    )
    citations: list[CitedProvision] = Field(
        description="Every provision relied on, including definitions, exclusions, "
        "overrides and supporting recitals, each with why it applies."
    )
    proposed_outcome: Outcome
    reasoning_summary: str = Field(
        description="One to three plain sentences naming the article or annex "
        "point that decides it."
    )


@dataclass
class Assessment:
    """One agent run: its submission and what it cost."""

    findings: Findings
    lookups: int
    model_turns: int
    input_tokens: int
    output_tokens: int
    # The agent was made to submit before it chose to (calls, tokens or turns).
    budget_exhausted: bool
