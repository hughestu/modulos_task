"""The agent behind a classification: a LangChain tool-calling loop.

The model looks up provisions with the tools in `agent_tools` and answers by
calling `submit_classification` (`Findings`). Limits live here, in code: lookups,
model turns, input tokens and wall-clock time. When a limit is reached the model
is made to submit. Routes get the classifier as a dependency (`ClassifierDep`).
"""

import asyncio
import json
import logging
from functools import lru_cache
from typing import Annotated, Protocol

from fastapi import Depends
from langchain.chat_models import init_chat_model
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from pydantic import ValidationError

from api.classifications.agent_tools import LOOKUP_TOOLS, run_tool, tool_name
from api.classifications.findings import Assessment, Findings
from api.classifications.legal_texts import LegalTexts, get_legal_texts
from api.classifications.prompt import MAX_LOOKUPS, build_system_prompt, wrap_use_case
from config import cfg

logger = logging.getLogger(__name__)

SUBMIT = tool_name(Findings)
# Hard caps. A normal run is 2-5 lookups and 3-6 turns.
MAX_MODEL_TURNS = 10
MAX_INPUT_TOKENS = 60_000
TIMEOUT_SECONDS = 90


class ClassifierError(Exception):
    """The model could not be reached, refused, or gave no usable answer."""


class Classifier(Protocol):
    model_name: str

    async def classify(self, text: str) -> Assessment: ...


class _Run:
    """Counters for one classification."""

    def __init__(self) -> None:
        self.lookups = 0
        self.turns = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.forced = False
        self.seen: dict[str, str] = {}

    def over_budget(self) -> bool:
        return (
            self.lookups >= MAX_LOOKUPS
            or self.input_tokens >= MAX_INPUT_TOKENS
            or self.turns >= MAX_MODEL_TURNS - 1
        )

    def assessment(self, findings: Findings) -> Assessment:
        return Assessment(
            findings=findings,
            lookups=self.lookups,
            model_turns=self.turns,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            budget_exhausted=self.forced,
        )


class LangChainClassifier:
    """Runs the agent on the chat model named by `model` (`<provider>:<model>`)."""

    def __init__(
        self, model: str, api_key: str, max_tokens: int, texts: LegalTexts
    ) -> None:
        self.model_name = model
        self._texts = texts
        self._system = build_system_prompt(texts)
        chat_model = init_chat_model(model, api_key=api_key, max_tokens=max_tokens)
        # The same tools on every turn keeps the prompt prefix cacheable; only
        # `tool_choice` changes when the model must submit.
        tools = [*LOOKUP_TOOLS, Findings]
        self._free = chat_model.bind_tools(tools, tool_choice="required", strict=True)
        self._submit = chat_model.bind_tools(tools, tool_choice=SUBMIT, strict=True)

    async def classify(self, text: str) -> Assessment:
        try:
            async with asyncio.timeout(TIMEOUT_SECONDS):
                return await self._run(text)
        except ClassifierError:
            raise
        except TimeoutError as exc:
            raise ClassifierError(
                f"{self.model_name} took over {TIMEOUT_SECONDS}s"
            ) from exc
        except Exception as exc:
            raise ClassifierError(
                f"{self.model_name} gave no verdict ({type(exc).__name__}: {exc})"
            ) from exc

    async def _run(self, text: str) -> Assessment:
        messages: list[BaseMessage] = [
            SystemMessage(self._system),
            HumanMessage(wrap_use_case(text)),
        ]
        run = _Run()
        repairs = 0
        must_submit = False
        while run.turns < MAX_MODEL_TURNS:
            if run.over_budget() and not must_submit:
                must_submit = run.forced = True
            reply = await (self._submit if must_submit else self._free).ainvoke(
                messages
            )
            run.turns += 1
            if reply.usage_metadata:
                run.input_tokens += reply.usage_metadata["input_tokens"]
                run.output_tokens += reply.usage_metadata["output_tokens"]
            messages.append(reply)
            if not reply.tool_calls:
                messages.append(HumanMessage("Answer with a tool call."))
                continue
            for call in reply.tool_calls:
                call_id = call.get("id") or ""
                if call["name"] == SUBMIT:
                    try:
                        findings = Findings.model_validate(call["args"])
                    except ValidationError as exc:
                        repairs += 1
                        if repairs > 1:
                            raise ClassifierError(
                                f"{self.model_name} submitted invalid findings "
                                f"twice: {exc}"
                            ) from exc
                        must_submit = True
                        content = f"Invalid submission, fix and resubmit: {exc}"
                    else:
                        self._log(run, findings)
                        return run.assessment(findings)
                else:
                    content = self._lookup(run, call["name"], call["args"])
                messages.append(ToolMessage(content, tool_call_id=call_id))
        raise ClassifierError(
            f"{self.model_name} did not submit within {MAX_MODEL_TURNS} turns"
        )

    def _lookup(self, run: _Run, name: str, args: dict[str, object]) -> str:
        """Answer one lookup, counting it against the budget."""
        if run.lookups >= MAX_LOOKUPS:
            return json.dumps(
                {"error": "No lookups left: call submit_classification now."}
            )
        run.lookups += 1
        remaining = MAX_LOOKUPS - run.lookups
        key = f"{name}:{json.dumps(args, sort_keys=True)}"
        if key in run.seen:
            return json.dumps(
                {
                    "note": "Same call already answered above.",
                    "calls_remaining": remaining,
                }
            )
        run.seen[key] = run_tool(name, args, self._texts, remaining)
        return run.seen[key]

    def _log(self, run: _Run, findings: Findings) -> None:
        logger.info(
            "classified as %s: %d lookups, %d turns, %d in / %d out tokens%s",
            findings.proposed_outcome,
            run.lookups,
            run.turns,
            run.input_tokens,
            run.output_tokens,
            ", forced to submit" if run.forced else "",
        )


@lru_cache
def get_classifier() -> Classifier:
    """One classifier for the process, made on first use."""
    return LangChainClassifier(
        model=cfg.LLM_MODEL,
        api_key=cfg.LLM_API_KEY.get_secret_value(),
        max_tokens=cfg.LLM_MAX_TOKENS,
        texts=get_legal_texts(),
    )


ClassifierDep = Annotated[Classifier, Depends(get_classifier)]
