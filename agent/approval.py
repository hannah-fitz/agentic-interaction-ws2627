import json
import sys
from typing import Any, Protocol

from .context import RunContext
from .logger import write_log


# Protocol that specifies the interface: 
# An approval gate must provide an approve() method returning bool.
class ApprovalGate(Protocol):
    def approve(self, tool_name: str, arguments: dict[str, Any] | None,) -> bool:
        ...


# Direct implementation of the protocol ApprovalGate
class DirectApprovalGate:
    def approve(self, tool_name: str, arguments: dict[str, Any] | None) -> bool:
        return True


# Preview implementation of the protocol ApprovalGate
class PreviewApprovalGate:
    def __init__(self, context: RunContext, auto_approve: bool = False) -> None:
        self.context = context
        self.auto_approve = auto_approve

    def approve(self, tool_name: str, arguments: dict[str, Any] | None) -> bool:
        write_log(
            self.context,
            event="approval_request",
            ok=True,
            duration_ms=0,
            tool=tool_name,
            args=arguments,
        )

        if self.auto_approve:
            approved = True
        else:
            action_details = json.dumps(
                arguments,
                ensure_ascii=False,
                sort_keys=True,
            )
            sys.stderr.write(
                f"Approval required for irreversible action: {action_details}\n"
                "Approve? [yes/no]: "
            )
            sys.stderr.flush()
            response = sys.stdin.readline().strip().casefold()
            approved = response in {"yes", "y", "ja", "j"}

        write_log(
            self.context,
            event="approval_granted" if approved else "approval_denied",
            ok=approved,
            duration_ms=0,
            tool=tool_name,
        )
        return approved


def create_approval_gate(context: RunContext, auto_approve: bool = False) -> ApprovalGate:
    if context.condition == "direct":
        return DirectApprovalGate()
    if context.condition == "preview":
        return PreviewApprovalGate(context, auto_approve)
    raise ValueError(f"Unsupported approval condition: {context.condition!r}")


def parse_approval_arguments(raw_arguments: str) -> dict[str, Any] | None:
    try:
        arguments = json.loads(raw_arguments)
    except (TypeError, json.JSONDecodeError):
        return None

    return arguments if isinstance(arguments, dict) else None
