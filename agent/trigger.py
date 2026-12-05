from datetime import datetime, time
import json
import os
from typing import Any

from .config import MODEL, get_condition
from .context import RunContext
from .logger import create_run_log, write_log
from .runner import run_agent
from .system_prompt import SYSTEM_PROMPT
from .util import getContext


TRIGGER_SYSTEM_PROMPT = SYSTEM_PROMPT + (
    "Du erhältst keinen direkten Nutzerauftrag, sondern hast dich selbst dazu entschieden, "
    "dich bei dem Nutzer zu melden. "
    "Nutze zuerst verfügbare Kontext-, Kalender-, Wetter- oder Verbindungsdaten, um "
    "festzustellen, ob daraus eine konkrete, zeitlich passende und tatsächlich "
    "machbare Aufgabe für dich folgt. Schlage dem Nutzer gegebenenfalls Verbesserungen oder eine Lösung vor"
    "und nutze Tools, wenn nötig. Wenn nichts zu tun ist, nenne den "
    "Grund. Denk daran, dass du den Nutzer möglicherweise gerade unterbrichst, also sei höflich und "
    "vorsichtig."
)

# -----------------------------------------------------
# Bestimmt die Zeit, die durch Umgebungsvariablen übergeben
# oder im Kontext angegeben wird
# -----------------------------------------------------
def _effective_now(context: dict[str, Any]) -> datetime:
    now_string = os.getenv("NOW") or context.get("now")
    if not isinstance(now_string, str) or not now_string:
        raise ValueError("NOW oder context.now muss ein ISO-Datum mit Uhrzeit enthalten.")
    try:
        return datetime.fromisoformat(now_string)
    except ValueError as exc:
        raise ValueError("NOW muss das ISO-Format YYYY-MM-DDTHH:MM verwenden.") from exc


# -----------------------------------------------------
# Prüft, ob der momentane Zeitpunkt in Quiet Hours liegt
# -----------------------------------------------------
def check_in_quiet_hours(context: dict[str, Any], now: datetime) -> bool:
    quiet_hours = context.get("quiet_hours")
    if (
        not isinstance(quiet_hours, list)
        or len(quiet_hours) != 2
        or not all(isinstance(value, str) for value in quiet_hours)
    ):
        raise ValueError("context.quiet_hours muss Start- und Endzeit enthalten.")

    start = time.fromisoformat(quiet_hours[0])
    end = time.fromisoformat(quiet_hours[1])
    current_time = now.time().replace(tzinfo=None)

    if start <= end:
        return start <= current_time <= end
    return current_time >= start or current_time <= end


# -----------------------------------------------------
# Loggt, dass der Trigger-Agent inaktiv bleibt
# -----------------------------------------------------
def _log_inactive_trigger(
    condition: str,
    signal: str | None,
    reason: str,
    effective_now: datetime | None = None,
) -> None:
    run_id, log_file = create_run_log()
    context = RunContext(
        run_id=run_id,
        log_file=log_file,
        condition=condition,
        model=MODEL or "",
        origin="triggered",
        signal=signal,
    )
    write_log(
        context,
        event="trigger_check",
        ok=True,
        duration_ms=0,
        effective_time=effective_now.isoformat() if effective_now else None,
    )
    write_log(
        context,
        event="no_action",
        ok=True,
        duration_ms=0,
        reason=reason,
    )


# -----------------------------------------------------
# Agent ausführen, wenn er durch Trigger-Signale aktiviert wird
# -----------------------------------------------------
def run_triggered_agent() -> str:
    condition = get_condition()
    context = json.loads(getContext())
    signals = context.get("signals") or []
    signal_for_log = json.dumps(signals, ensure_ascii=False) if signals else None

    if not context.get("available", True):
        reason = "Kontextdaten sind nicht verfügbar. Agent bleibt inaktiv."
        _log_inactive_trigger(condition, signal_for_log, reason)
        return reason

    effective_now = _effective_now(context)
    if check_in_quiet_hours(context, effective_now):
        reason = (
            f"Quiet Hours ({effective_now.isoformat()}): "
            "Agent bleibt inaktiv."
        )
        _log_inactive_trigger(
            condition,
            signal_for_log,
            reason,
            effective_now,
        )
        return reason

    if not signals:
        reason = "Kein Trigger-Signal vorhanden. Agent bleibt inaktiv."
        _log_inactive_trigger(condition, None, reason, effective_now)
        return reason

    if not isinstance(signals, list) or not all(
        isinstance(signal, dict) for signal in signals
    ):
        raise ValueError("context.signals muss eine Liste von Signal-Objekten sein.")

    question = (
        f"Prüfe für den Zeitpunkt {effective_now.isoformat()}, ob aus den "
        f"internen Trigger-Signalen {signal_for_log} und den verfügbaren Kontext-, Kalender-, "
        "Wetter- oder Verbindungsdaten folgt, dass es etwas zu tun gibt oder du einen " 
        "Vorschlag vorbringen könntest. Nenne dem Nutzer keine Implementierungsdetails."
        "Wenn es nichts zu tun oder zu verbessern gibt, erkläre warum."
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": TRIGGER_SYSTEM_PROMPT}
    ]

    return run_agent(
        question,
        messages,
        origin="triggered",
        signal=signal_for_log,
    )
