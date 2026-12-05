import os
import sys
from dataclasses import replace
from time import perf_counter
from typing import Any

from openai import OpenAI

from .config import API_KEY, BASE_URL, MODEL, get_condition, validate_configuration
from .context import RunContext
from .logger import create_run_log, write_log
from .approval import create_approval_gate
from .system_prompt import SYSTEM_PROMPT
from .tool_registry import TOOL_REGISTRY, TOOL_SPECS
from .tool_execution import process_tool_call


MAX_TOOL_CALLS = 8

# -----------------------------------------------------
# Antwort vom Model fordern (mit oder ohne Tool)
# -----------------------------------------------------

def request_model_response(client: OpenAI, messages: list[dict[str, Any]], context: RunContext) -> tuple[Any, list[Any]]:
    response = client.chat.completions.create(
        model=context.model,
        messages=messages,
        tools=TOOL_SPECS,
        tool_choice="auto",
    )

    assistant_message = response.choices[0].message
    return assistant_message, assistant_message.tool_calls or []


# -----------------------------------------------------
# Koordination: Model -> Tool -> Model
# -----------------------------------------------------

def run_agent(
    question: str,
    messages: list[dict[str, Any]] | None = None,
    *,
    origin: str = "requested",
    signal: str | None = None,
) -> str:
    conversation = messages if messages is not None else []
    run_id, log_file = create_run_log()
    raw_condition = os.getenv("CONDITION")
    context = RunContext(
        run_id=run_id,
        log_file=log_file,
        condition=raw_condition,
        model=MODEL,
        origin=origin,
        signal=signal,
    )
    write_log(
        context,
        event="user_task",
        ok=True,
        duration_ms=0,
        question=question,
    )
    step = "configuration"
    step_started = perf_counter()
    tool_name = None
    arguments = None
    tool_calls_executed = 0

    try:
        condition = get_condition()
        context = replace(context, condition=condition)
        approval_gate = create_approval_gate(
            context,
            auto_approve=os.getenv("AUTO_APPROVE") == "1",
        )
        validate_configuration()
        client = OpenAI(base_url=BASE_URL, api_key=API_KEY)

        if not conversation:
            conversation.append({"role": "system", "content": SYSTEM_PROMPT})
        conversation.append({"role": "user", "content": question})

        # Loop: Solange das Modell Tool-Aufrufe zurückgibt, diese ausführen und die Ergebnisse wieder an das Modell übergeben.
        while True:
            step = "model_response"
            step_started = perf_counter()
            assistant_message, tool_calls = request_model_response(
                client,
                conversation,
                context,
            )

            if not tool_calls:
                answer = assistant_message.content
                if not answer:
                    raise RuntimeError("Das Modell hat keine Antwort geliefert.")

                write_log(
                    context,
                    event="final",
                    ok=True,
                    duration_ms=round((perf_counter() - step_started) * 1000, 2),
                )
                conversation.append({"role": "assistant", "content": answer})
                return answer

            conversation.append(
                {
                    "role": "assistant",
                    "content": assistant_message.content,
                    "tool_calls": [
                        {
                            "id": tool_call.id,
                            "type": "function",
                            "function": {
                                "name": tool_call.function.name,
                                "arguments": tool_call.function.arguments,
                            },
                        }
                        for tool_call in tool_calls
                    ],
                }
            )

            if condition == "preview" and assistant_message.content:
                sys.stderr.write(f"Plan: {assistant_message.content}\n")
                sys.stderr.flush()

            # Alle Tool-Aufrufe einen nach dem anderen ausführen und hochzählen
            for tool_call in tool_calls:
                tool_name = tool_call.function.name
                tool_calls_executed += 1
                tool_result = process_tool_call(
                    tool_call,
                    context,
                    approval_gate,
                )

                registration = TOOL_REGISTRY.get(tool_name)
                if (
                    condition == "direct"
                    and registration is not None
                    and registration.irreversible
                ):
                    sys.stderr.write(
                        f"Report: irreversible action '{tool_name}' result: "
                        f"{tool_result}\n"
                    )
                    sys.stderr.flush()

                conversation.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_result,
                    }
                )

                if tool_calls_executed >= MAX_TOOL_CALLS:
                    step = "step_limit"
                    step_started = perf_counter()
                    raise RuntimeError(
                        f"Das Limit von {MAX_TOOL_CALLS} Tool-Aufrufen wurde erreicht. "
                        "Bitte stelle eine Frage, die weniger Tool-Aufrufe erfordert."
                    )

    except Exception as exc:
        write_log(
            context,
            event="error",
            ok=False,
            duration_ms=round((perf_counter() - step_started) * 1000, 2),
            tool=tool_name,
            args=arguments,
            step=step,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        raise
