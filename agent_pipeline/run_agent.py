import argparse
import asyncio
import json
import logging
import os
import re
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import yaml

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    ToolMessage,
)
from iat_agent.interfaces.interfaces import (
    ConfigCrate,
    InputCrate,
)
from iat_agent.pipelines.pipeline import IATAgentPipeline

from agent_pipeline.helpdesk_session import (
    HelpdeskSession,
    format_summary,
    remove_step_labels,
)
from agent_pipeline.helpdesk_tools import (
    SearchSupportInput,
    DocumentSectionInput,
    RecordOutcomeInput,
    EscalationSummaryInput,
)


CONFIG_PATH = (
    Path(__file__).resolve().parent / "agent_config.yaml"
)

TURN_TIMEOUT_SECONDS = 420
HISTORY_EXCHANGES = 2

TOOL_NAMES = {
    "search_support_knowledge",
    "get_support_document_section",
    "record_troubleshooting_outcome",
    "prepare_escalation_summary",
}


def show_json(value):
    print(
        json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )


async def build_agent(session):
    for name in (
        "IAT_IT_USER",
        "IAT_IT_PASSWORD",
        "IAT_IT_DSN",
    ):
        if not os.environ.get(name):
            raise RuntimeError(
                f"Missing environment variable: {name}"
            )

    if os.environ["IAT_IT_USER"].upper() != "IT_SUPPORT_APP":
        raise RuntimeError(
            "Use the IT_SUPPORT_APP database user."
        )

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = ConfigCrate(**yaml.safe_load(file))

    schemas = {
        "search_support_knowledge": SearchSupportInput,
        "get_support_document_section": DocumentSectionInput,
        "record_troubleshooting_outcome": RecordOutcomeInput,
        "prepare_escalation_summary": EscalationSummaryInput,
    }

    for name, schema in schemas.items():
        config.lambdas[name].lambda_schema = schema

    for name in (
        "record_troubleshooting_outcome",
        "prepare_escalation_summary",
    ):
        config.lambdas[name].config = session

    print("Building IAT agent...")
    print("Model:", config.llms["local_model"].model)
    print("Tools:", ", ".join(sorted(TOOL_NAMES)))

    pipeline = await IATAgentPipeline.instantiate(config)

    logging.getLogger("iat-agent").setLevel(logging.WARNING)

    return pipeline


async def run_turn(
    pipeline,
    session,
    history,
    question,
    details=None,
):
    started = perf_counter()

    if details is None:
        details = {}

    details.update(
        status="ERROR",
        answer=None,
        error=None,
        tools=[],
        new_step_id=None,
        elapsed_seconds=0.0,
    )

    outcome_count = len(session.outcomes)
    summary_count = len(session.summaries)

    session.add_employee_message(question)

    human = HumanMessage(
        content=question,
        id=uuid4().hex,
    )

    inputs = [*history, human]
    input_ids = {message.id for message in inputs}

    remembered_answer = (
        "No completed answer was available for this turn."
    )

    try:
        result = await asyncio.wait_for(
            pipeline.lowcode_pipeline_async(
                pipeline_input=InputCrate(
                    pipeline_placeholders={
                        "messages": inputs,
                    }
                ),
                predefined_runtime_graph_label="helpdesk_graph",
                framework_config={
                    "recursion_limit": 8,
                },
            ),
            timeout=TURN_TIMEOUT_SECONDS,
        )

        messages = result.output["messages"]

        model_messages = [
            message
            for message in messages
            if isinstance(message, AIMessage)
            and message.id not in input_ids
        ]

        for number, message in enumerate(
            model_messages,
            start=1,
        ):
            usage = message.usage_metadata or {}
            metadata = message.response_metadata or {}

            print(
                f"\n[Model {number}] "
                f"input_tokens={usage.get('input_tokens')} "
                f"output_tokens={usage.get('output_tokens')} "
                f"finish={metadata.get('finish_reason')}"
            )

            if metadata.get("finish_reason") == "length":
                print(
                    "\n[Diagnostic only — incomplete model response]"
                )

                show_json(
                    message.model_dump(
                        include={
                            "content",
                            "tool_calls",
                            "invalid_tool_calls",
                            "additional_kwargs",
                        }
                    )
                )

                print("[End diagnostic]")

        evidence_returned = False
        confirmations = []

        for message in messages:
            if not isinstance(message, ToolMessage):
                continue

            if message.name not in TOOL_NAMES:
                continue

            try:
                payload = json.loads(message.content)
            except (TypeError, ValueError):
                payload = {}

            if not isinstance(payload, dict):
                payload = {}

            status = payload.get(
                "status",
                getattr(message, "status", "unknown"),
            )

            print(
                f"[Tool result] {message.name}: {status}"
            )

            details["tools"].append(
                {
                    "name": message.name,
                    "status": status,
                }
            )

            if message.name in {
                "record_troubleshooting_outcome",
                "prepare_escalation_summary",
            }:
                confirmation = payload.get("confirmation")

                if (
                    isinstance(confirmation, str)
                    and confirmation.strip()
                ):
                    confirmations.append(
                        confirmation.strip()
                    )

            if (
                getattr(message, "status", None) == "error"
                or status == "ERROR"
            ):
                raise RuntimeError(
                    f"Tool failed: {message.name}"
                    f"Details: {message.content}"
                )

            if (
                message.name in {
                    "search_support_knowledge",
                    "get_support_document_section",
                }
                and status in {"CANDIDATES", "FOUND"}
            ):
                evidence_returned = True

        if any(
            (message.response_metadata or {}).get(
                "finish_reason"
            ) == "length"
            for message in model_messages
        ):
            raise RuntimeError(
                "The model reached its generation limit. "
                "No completed answer is displayed. "
                "See the diagnostic block above."
            )

        if not model_messages or not messages:
            raise RuntimeError(
                "No new assistant response was returned."
            )

        final = messages[-1]

        if not isinstance(final, AIMessage):
            raise RuntimeError(
                "No final assistant message was returned."
            )

        if final.tool_calls or final.invalid_tool_calls:
            raise RuntimeError(
                "The response has an unfinished or invalid tool call."
            )

        if not isinstance(final.content, str):
            raise RuntimeError(
                "The final answer was not plain text."
            )

        answer = final.content

        if "</think>" in answer:
            answer = answer.rsplit("</think>", 1)[1]
        elif "<think>" in answer:
            raise RuntimeError(
                "The response contains unfinished thinking."
            )

        answer = answer.strip()

        if evidence_returned:
            answer = remove_step_labels(answer)

        elif confirmations:
            # Format actual tool receipts for operation-only turns.
            # Tool selection and execution remain in the IAT agent.
            answer = "\n".join(
                dict.fromkeys(confirmations)
            )

        if not answer:
            raise RuntimeError(
                "The model returned no completed answer."
            )

        print("\nAssistant:\n" + answer)
        remembered_answer = answer

        if evidence_returned:
            step_id = session.add_guidance(
                answer,
                track_as_step=bool(
                    re.search(
                        r"^\s*\d+[.)]\s+",
                        answer,
                        flags=re.MULTILINE,
                    )
                ),
            )

            if step_id:
                print(f"\n[Step ID] {step_id}")

                print(
                    f"When ready, report: {step_id}: "
                    "SUCCESS, FAILURE or SKIPPED"
                )

                remembered_answer += (
                    f"\n[Step ID] {step_id}"
                )

                details["new_step_id"] = step_id

        details["status"] = "COMPLETE"
        details["answer"] = answer

    except asyncio.TimeoutError:
        details["error"] = (
            f"The turn exceeded {TURN_TIMEOUT_SECONDS} seconds."
        )

        print("\n[Error] " + details["error"])

    except Exception as error:
        details["error"] = (
            f"{type(error).__name__}: {error}"
        )

        print("\n[Error] " + details["error"])

    finally:
        # Completed tool operations remain visible
        # if a later model call fails.
        for outcome in session.outcomes[outcome_count:]:
            print(
                f"\n[Outcome recorded] "
                f"{outcome['step_id']}: "
                f"{outcome['result']} "
                "(employee reported)"
            )

        for draft in session.summaries[summary_count:]:
            print("\n" + format_summary(draft))

            remembered_answer += (
                f"\n[Summary ID] {draft['summary_id']}"
            )

        details["elapsed_seconds"] = round(
            perf_counter() - started,
            2,
        )

        print(
            f"\n[Timing] "
            f"{details['elapsed_seconds']:.2f} seconds"
        )

    history.extend(
        [
            human,
            AIMessage(
                content=remembered_answer,
                id=uuid4().hex,
            ),
        ]
    )

    return history[-2 * HISTORY_EXCHANGES:]


async def main():
    parser = argparse.ArgumentParser(
        description="Local IAT helpdesk assistant."
    )

    parser.add_argument(
        "question",
        nargs="?",
        help=(
            "Optional single question; "
            "omit for interactive mode."
        ),
    )

    args = parser.parse_args()

    session = HelpdeskSession()
    pipeline = await build_agent(session)
    history = []

    if args.question is not None:
        if not args.question.strip():
            raise ValueError(
                "Question must not be empty."
            )

        await run_turn(
            pipeline,
            session,
            history,
            args.question.strip(),
        )
        return

    print("\nIT Support Helpdesk Assistant")

    print(
        "Commands: /reset, /steps, /outcomes, "
        "/summaries, /exit"
    )

    print(
        "The last two exchanges are sent "
        "as conversation history."
    )

    print(
        "Session records and drafts are held "
        "in memory until reset or exit."
    )

    print(
        "Use /reset when starting a different issue."
    )

    print(
        "One numbered procedure is tracked as one step."
    )

    print(
        "Escalation summaries are drafts; "
        "no tickets are submitted."
    )

    print(
        "Do not enter passwords or verification codes."
    )

    while True:
        try:
            question = input("\nYou: ").strip()
        except EOFError:
            break

        if not question:
            continue

        command = question.lower()

        if command == "/exit":
            break

        if command == "/reset":
            session.reset()
            history.clear()

            print(
                "Assistant: Conversation, steps, "
                "outcomes and drafts cleared."
            )
            continue

        if command == "/steps":
            show_json(
                list(session.steps.values())
            )
            continue

        if command == "/outcomes":
            show_json(session.outcomes)
            continue

        if command == "/summaries":
            if not session.summaries:
                print(
                    "No escalation drafts have been prepared."
                )

            for draft in session.summaries:
                print("\n" + format_summary(draft))

            continue

        if question.startswith("/"):
            print(
                "Use /reset, /steps, /outcomes, "
                "/summaries or /exit."
            )
            continue

        history = await run_turn(
            pipeline,
            session,
            history,
            question,
        )


if __name__ == "__main__":
    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print(
            "\nStopped. In-memory records are not saved."
        )

    except Exception as error:
        print(
            f"\n[Error] {type(error).__name__}: {error}"
        )

        raise SystemExit(1)