"""Classify an AI use case under the EU AI Act, and keep the result."""

import logging
import time

from fastapi import APIRouter, HTTPException, status

from api.classifications.classifier import ClassifierDep, ClassifierError
from api.classifications.decision import decide
from api.classifications.legal_texts import LegalTexts, LegalTextsDep
from api.classifications.models import ClassificationDb
from api.classifications.schemas import (
    Citation,
    ClassificationCreate,
    ClassificationResponse,
)
from api.db.db import SessionDep
from core.types import RISK_LEVEL

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/classifications", tags=["classifications"])

classifier_unavailable_exception = HTTPException(
    status_code=status.HTTP_502_BAD_GATEWAY,
    detail="The classifier could not answer. Please try again.",
)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_classification(
    body: ClassificationCreate,
    db: SessionDep,
    classifier: ClassifierDep,
    texts: LegalTextsDep,
) -> ClassificationResponse:
    started = time.perf_counter()
    try:
        assessment = await classifier.classify(body.text)
    except ClassifierError:
        logger.exception("classification failed")
        raise classifier_unavailable_exception from None
    latency_ms = round((time.perf_counter() - started) * 1000)
    decision = decide(assessment, texts)
    findings = assessment.findings

    record = ClassificationDb(
        text=body.text,
        risk=RISK_LEVEL[decision.outcome],
        outcome=decision.outcome,
        reason=findings.reasoning_summary,
        needs_review=decision.needs_review,
        review_reasons=decision.review_reasons,
        missing_information=findings.missing_information,
        citations=[c.model_dump() for c in decision.citations],
        findings=findings.model_dump(mode="json"),
        model=classifier.model_name,
        lookups=assessment.lookups,
        model_turns=assessment.model_turns,
        input_tokens=assessment.input_tokens,
        output_tokens=assessment.output_tokens,
        latency_ms=latency_ms,
        created_at=int(time.time()),
    )
    db.add(record)
    await db.commit()
    logger.info(
        "classification %d: %s, review=%s, %d ms",
        record.id,
        record.outcome,
        record.needs_review,
        latency_ms,
    )
    return to_response(record, texts)


def to_response(record: ClassificationDb, texts: LegalTexts) -> ClassificationResponse:
    """The stored verdict, with each cited id resolved to the Act's own text."""
    citations: list[Citation] = []
    for cited in record.citations:
        p = texts.get(cited["id"])
        if p is None:  # `data/` was rebuilt without it since
            continue
        kind = texts.quote_type(p)
        citations.append(
            Citation(
                id=p.id,
                provision=p.provision,
                quote_type=p.quote_type,
                quote_type_meaning=kind.meaning,
                binding=kind.binding,
                content=p.content,
                why=cited["why"],
            )
        )
    return ClassificationResponse(
        id=record.id,
        text=record.text,
        risk=record.risk,
        outcome=record.outcome,
        reason=record.reason,
        needs_review=record.needs_review,
        review_reasons=record.review_reasons,
        missing_information=record.missing_information,
        citations=citations,
        model=record.model,
        created_at=record.created_at,
    )
