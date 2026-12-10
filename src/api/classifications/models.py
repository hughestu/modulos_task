"""Every text the API has classified, with the verdict it got."""

from sqlalchemy import JSON, Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.db.base import Base
from core.types import Outcome, RiskLevel


class ClassificationDb(Base):
    __tablename__ = "classification"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    risk: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel))
    # The finer answer behind `risk`.
    outcome: Mapped[Outcome] = mapped_column(Enum(Outcome))
    # The model's explanation of its verdict.
    reason: Mapped[str] = mapped_column(Text)
    # Whether a person should check this verdict, and why.
    needs_review: Mapped[bool] = mapped_column()
    review_reasons: Mapped[list[str]] = mapped_column(JSON)
    # What the text left out that the verdict depends on.
    missing_information: Mapped[list[str]] = mapped_column(JSON)
    # `{"id", "why"}` pairs; the quoted text comes from `data/` at response time.
    citations: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    # The agent's full submission, for audit. Null for rows from before it was kept.
    findings: Mapped[dict[str, object] | None] = mapped_column(JSON)
    # Which LLM answered, as `cfg.LLM_MODEL` named it then.
    model: Mapped[str] = mapped_column(String(100))
    # Monitoring; null for rows from before it was kept.
    # Tool calls before the agent submitted.
    lookups: Mapped[int | None] = mapped_column()
    model_turns: Mapped[int | None] = mapped_column()
    input_tokens: Mapped[int | None] = mapped_column()
    output_tokens: Mapped[int | None] = mapped_column()
    latency_ms: Mapped[int | None] = mapped_column()
    # Unix seconds.
    created_at: Mapped[int] = mapped_column()
