import json
from time import perf_counter
from typing import Any

from .approval import ApprovalGate, parse_approval_arguments
from .context import RunContext
from .logger import write_log
from .tool_registry import TOOL_REGISTRY, ToolRegistration


def process_tool_call(tool_call: Any, context: RunContext, approval_gate: ApprovalGate) -> str:
    tool_name = tool_call.function.name
    registration = TOOL_REGISTRY.get(tool_name)

    if registration is not None and registration.irreversible:
        arguments = parse_approval_arguments(tool_call.function.arguments)
        if not approval_gate.approve(tool_name, arguments):
            return json.dumps(
                {
                    "approved": False,
                    "status": "denied",
                    "message": "The irreversible action was not approved.",
                },
                ensure_ascii=False,
            )

    return _execute_tool_call(tool_call, context, registration)


def _execute_tool_call(
    tool_call: Any,
    context: RunContext,
    registration: ToolRegistration | None,
) -> str:
    tool_name = tool_call.function.name
    step_started = perf_counter()

    try:
        arguments = json.loads(tool_call.function.arguments)
        if not isinstance(arguments, dict):
            raise ValueError("Tool-Argumente müssen ein JSON-Objekt sein.")
    except (TypeError, ValueError) as exc:
        write_log(
            context,
            event="tool_call",
            ok=False,
            duration_ms=round((perf_counter() - step_started) * 1000, 2),
            tool=tool_name,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        tool_result = json.dumps(
            {"error": {"type": type(exc).__name__, "message": str(exc)}},
            ensure_ascii=False,
        )
        write_log(
            context,
            event="tool_result",
            ok=False,
            duration_ms=0,
            tool=tool_name,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        return tool_result

    write_log(
        context,
        event="tool_call",
        ok=True,
        duration_ms=round((perf_counter() - step_started) * 1000, 2),
        tool=tool_name,
        args=arguments,
    )

    step_started = perf_counter()
    try:
        if registration is None:
            raise RuntimeError("Unbekanntes Tool angefordert.")
        tool_result = registration.handler(**arguments)
    except Exception as exc:
        tool_result = json.dumps(
            {
                "error": {
                    "type": type(exc).__name__,
                    "message": str(exc),
                }
            },
            ensure_ascii=False,
        )
        write_log(
            context,
            event="tool_result",
            ok=False,
            duration_ms=round((perf_counter() - step_started) * 1000, 2),
            tool=tool_name,
            args=arguments,
            error_type=type(exc).__name__,
            error=str(exc),
        )
    else:
        write_log(
            context,
            event="tool_result",
            ok=True,
            duration_ms=round((perf_counter() - step_started) * 1000, 2),
            tool=tool_name,
            args=arguments,
        )

    return tool_result
