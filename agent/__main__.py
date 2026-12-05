import sys
from typing import Any

from .runner import run_agent
from .trigger import run_triggered_agent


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
            answer = run_agent(question, messages)
            print(answer)

            if not sys.stdin.isatty():
                return 0

            while True:
                try:
                    question = input("Du (oder 'exit' zum Beenden): ").strip()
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
