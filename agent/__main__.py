import json
import sys
from typing import Any

from .runner import run_agent
from .trigger import run_triggered_agent


def _action_was_denied(messages: list[dict[str, Any]]) -> bool:
    for message in messages:
        if message.get("role") != "tool":
            continue
        content = message.get("content")
        if not isinstance(content, str):
            continue
        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            continue
        if isinstance(result, dict) and result.get("status") == "denied":
            return True
    return False


def _asks_for_clarification(answer: str) -> bool:
    return answer.rstrip().endswith(("?", "？"))


# -----------------------------------------------------
# Einstiegspunkt für die Kommandozeilenanwendung
# -----------------------------------------------------

def main() -> int:
    if "--trigger" in sys.argv[1:]:
        if sys.argv[1:] != ["--trigger"]:
            print(
                "Fehler: --trigger darf nicht mit einer Aufgabe kombiniert werden.",
                file=sys.stderr,
            )
            return 2

        try:
            print(run_triggered_agent())
            return 0
        except Exception as exc:
            print(f"Fehler: {exc}", file=sys.stderr)
            return 1

    if len(sys.argv) < 2:
        print(
            'Fehler: Kalenderfrage fehlt. Beispiel: '
            'python -m agent "Was steht heute im Kalender?"',
            file=sys.stderr,
        )
        return 2

    question = " ".join(sys.argv[1:])
    messages: list[dict[str, Any]] = []

    try:
        while True:
            turn_start = len(messages)
            answer = run_agent(question, messages)
            turn_messages = messages[turn_start:]
            needs_clarification = (
                sys.stdin.isatty()
                and not _action_was_denied(turn_messages)
                and _asks_for_clarification(answer)
            )
            print(answer, file=sys.stderr if needs_clarification else sys.stdout)

            if not needs_clarification:
                return 0

            while True:
                try:
                    sys.stderr.write("Antwort auf die Rückfrage (oder 'exit'): ")
                    sys.stderr.flush()
                    question = input().strip()
                except EOFError:
                    return 0

                if question.casefold() in {"exit", "quit", "beenden"}:
                    return 0
                if question:
                    break
    except Exception as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
