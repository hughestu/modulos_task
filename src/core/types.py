from enum import StrEnum


class RiskLevel(StrEnum):
    """What a classification decided. SQLAlchemy stores the names (`HIGH_RISK`)."""

    HIGH_RISK = "high_risk"
    NOT_HIGH_RISK = "not_high_risk"


class Outcome(StrEnum):
    """The finer answer behind `RiskLevel`. SQLAlchemy stores the names."""

    HIGH_RISK = "high_risk"
    NOT_HIGH_RISK = "not_high_risk"
    # Article 5: banned. Shown as high-risk in `RiskLevel`.
    PROHIBITED = "prohibited"
    # Article 2, or not an AI system: the Act does not apply.
    OUT_OF_SCOPE = "out_of_scope"


RISK_LEVEL = {
    Outcome.HIGH_RISK: RiskLevel.HIGH_RISK,
    Outcome.PROHIBITED: RiskLevel.HIGH_RISK,
    Outcome.NOT_HIGH_RISK: RiskLevel.NOT_HIGH_RISK,
    Outcome.OUT_OF_SCOPE: RiskLevel.NOT_HIGH_RISK,
}
