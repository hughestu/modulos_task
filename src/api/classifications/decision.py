"""Turn the agent's findings into an outcome, review flags and citations.

The legal order lives here, in plain code: Article 2 scope, Article 5
prohibitions, Article 6(1) with Annex I, then Article 6(2) with Annex III and the
Article 6(3) exception and its profiling override. The agent states the facts;
this decides. A disagreement between the two sends the case to a person.
"""

from pydantic import BaseModel

from api.classifications.findings import AnnexIIIMatch, Assessment, CitedProvision
from api.classifications.legal_texts import LegalTexts
from core.types import Outcome

# Recitals the app adds to explain the deciding provisions.
MAX_ADDED_RECITALS = 2


class Decision(BaseModel):
    outcome: Outcome
    needs_review: bool
    review_reasons: list[str]
    # Ordered: what decides first, recitals last.
    citations: list[CitedProvision]


class _Checker:
    """Keeps the ids that exist and fit their field; notes the rest."""

    def __init__(self, texts: LegalTexts) -> None:
        self.texts = texts
        self.rejected: list[str] = []

    def ids(self, ids: list[str], prefix: str) -> list[str]:
        good = [i for i in ids if i.startswith(prefix) and i in self.texts.by_id]
        self.rejected += [i for i in ids if i not in good]
        return good


def _listed(
    matches: list[AnnexIIIMatch], check: _Checker, reasons: list[str]
) -> tuple[list[AnnexIIIMatch], list[str]]:
    """Annex III matches that stand, and the carve-outs considered (with the
    points a binding one removed)."""
    texts = check.texts
    listed: list[AnnexIIIMatch] = []
    carved: list[str] = []
    for m in matches:
        if (
            m.id not in texts.by_id
            or not m.id.startswith("ANX3-")
            or m.id == ("ANX3-INTRO")
        ):
            check.rejected.append(m.id)
            continue
        carve = texts.get(m.carve_out) if m.carve_out else None
        if m.carve_out and (carve is None or m.id not in carve.applies_to):
            check.rejected.append(m.carve_out)
            carve = None
        if carve is None:
            listed.append(m)
        elif carve.quote_type == "binding_exclusion":
            carved += [m.id, carve.id]  # cite the point and what carves it out
        else:
            reasons.append(
                f"{carve.provision} would take {m.id} out of high-risk, but only a "
                "recital says so: a person should decide whether it applies."
            )
            carved.append(carve.id)
            listed.append(m)
    return listed, carved


def decide(assessment: Assessment, texts: LegalTexts) -> Decision:
    f = assessment.findings
    check = _Checker(texts)
    reasons: list[str] = []

    scope = [
        i
        for i in check.ids(f.out_of_scope_by, "ART2-")
        if texts.by_id[i].effect == "out_of_scope"  # never ART2-12, open source
    ]
    prohibited = check.ids(f.prohibited_by, "ART5-1")
    laws = check.ids(f.annex_i_laws, "ANX1-")
    listed, carved = _listed(f.annex_iii, check, reasons)

    annex_i = (
        bool(laws)
        and f.safety_component_or_product is True
        and f.third_party_conformity_assessment is True
    )
    exception = bool(f.article_6_3_conditions) and f.significant_risk_of_harm is False
    profiling = f.profiles_natural_persons is True

    if f.is_ai_system is False:
        outcome = Outcome.OUT_OF_SCOPE
        reasons.append("Not an AI system under Article 3(1): a person should confirm.")
    elif scope:
        outcome = Outcome.OUT_OF_SCOPE
        reasons.append("Outside the Act under Article 2: a person should confirm.")
    elif prohibited:
        outcome = Outcome.PROHIBITED
        reasons.append("A prohibited practice under Article 5: a person must confirm.")
    elif annex_i or (listed and (not exception or profiling)):
        outcome = Outcome.HIGH_RISK
    else:
        outcome = Outcome.NOT_HIGH_RISK
        if listed:
            reasons.append(
                "Not high-risk only through the Article 6(3) exception. The provider "
                "must document that assessment (Article 6(4)): a person should sign "
                "it off."
            )
        if listed and f.profiles_natural_persons is None:
            reasons.append(
                "Unknown whether the system profiles natural persons, which would "
                "make it high-risk whatever Article 6(3) says."
            )

    if laws and not annex_i and outcome == Outcome.NOT_HIGH_RISK:
        if None in (f.safety_component_or_product, f.third_party_conformity_assessment):
            reasons.append(
                "Annex I route undecided: unknown whether the system is a safety "
                "component and whether the product needs third-party conformity "
                "assessment."
            )
    if not f.enough_information or f.missing_information:
        reasons.append("The use case leaves out facts that could change the answer.")
    if f.proposed_outcome != outcome:
        reasons.append(
            f"The agent proposed {f.proposed_outcome.value}, but its own findings "
            f"give {outcome.value}."
        )
    if assessment.budget_exhausted:
        reasons.append("The agent hit its lookup limit before it chose to submit.")

    deciding = scope + prohibited + laws + carved
    if laws:
        deciding.append("ART6-1")
    if listed:
        deciding += ["ART6-2", *(m.id for m in listed)]
        if f.article_6_3_conditions:
            deciding.append("X-ART6-3")
        if profiling:
            deciding.append("X-ART6-3-PROFILING")
    citations = _citations(f.citations, deciding, check)
    if check.rejected:
        reasons.append(
            "Ignored ids that do not exist or do not fit: "
            + ", ".join(sorted(set(check.rejected)))
            + "."
        )
    return Decision(
        outcome=outcome,
        needs_review=bool(reasons),
        review_reasons=reasons,
        citations=citations,
    )


def _citations(
    cited: list[CitedProvision], deciding: list[str], check: _Checker
) -> list[CitedProvision]:
    """The agent's citations, plus any deciding id and recital it left out."""
    texts = check.texts
    whys: dict[str, str] = {}
    for c in cited:
        if c.id not in texts.by_id:
            check.rejected.append(c.id)
        elif c.id not in whys:
            whys[c.id] = c.why
    for i in deciding:
        whys.setdefault(i, "Relied on for the decision.")
    if not any(texts.by_id[i].quote_type == "recital" for i in whys):
        _add_recitals(whys, deciding, texts)
    return [CitedProvision(id=i, why=whys[i]) for i in texts.ordered(list(whys))]


def _add_recitals(whys: dict[str, str], deciding: list[str], texts: LegalTexts) -> None:
    """Add a few recitals explaining the deciding ids, specific points first."""
    added = 0
    for i in sorted(dict.fromkeys(deciding), key=lambda i: i.startswith("ART6")):
        for r in texts.related(i, ["recital"]):
            if added < MAX_ADDED_RECITALS and r.id not in whys:
                whys[r.id] = f"Explains {texts.by_id[i].provision}."
                added += 1
