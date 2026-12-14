import json
from datetime import date as Date, datetime, time as Time
from pathlib import Path
from typing import Any

import requests
from agent.util import formatDate

from ..config import DATA_BASE_URL


# -----------------------------------------------------
# Tool-Definitionen
# -----------------------------------------------------

READ_CALENDAR_TOOL_NAME = "get_calendar_day"
CREATE_APPOINTMENT_TOOL_NAME = "create_appointment"

CALENDAR_WRITE_FILE = Path(__file__).resolve().parents[2] / "var" / "calendar.jsonl"


# Python-Liste, in der die Beschreibung des Tools für das Modell steht: Name, Zweck und erwartete Parameter.
READ_CALENDAR_TOOL = {
        "type": "function",
        "function": {
            "name": READ_CALENDAR_TOOL_NAME,
            "description": "Lädt die Kalendertermine für einen bestimmten Tag. Verwende dieses Tool, um Fragen zum Kalender zu beantworten.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "Das Datum im Format YYYY-MM-DD.",
                    }
                },
                "required": ["date"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    }


CREATE_APPOINTMENT_TOOL = {
    "type": "function",
    "function": {
        "name": CREATE_APPOINTMENT_TOOL_NAME,
        "description": "Erstellt einen neuen Kalendereintrag. Die Aktion ist unumkehrbar.",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Das Datum im Format YYYY-MM-DD.",
                },
                "start": {
                    "type": "string",
                    "description": "Die Startzeit.",
                },
                "end": {
                    "type": "string",
                    "description": "Die Endzeit.",
                },
                "title": {
                    "type": "string",
                    "description": "Der Titel des Termins.",
                },
            },
            "required": ["date", "start", "end", "title"],
            "additionalProperties": False,
        },
        "strict": True,
    },
}



# ------------------------------------------------------------
# Abrufen der Kalendertermine für einen bestimmten Tag (read)
# ------------------------------------------------------------

def get_calendar_day(date: str) -> str:

    parsed_date = formatDate(date)

    # Abrufen der Kalendertermine von der API
    url = f"{DATA_BASE_URL.rstrip('/')}/calendar/{parsed_date}.json"
    response = requests.get(url, timeout=15)


    # Fehlerbehandlung
    if response.status_code == 404:
        return json.dumps(
            {
                "available": False,
                "date": parsed_date.isoformat(),
            },
            ensure_ascii=False,
        )

    response.raise_for_status()


    # Rückgabe der Kalendertermine im JSON-Format
    return json.dumps(
        {
            "available": True,
            "date": parsed_date.isoformat(),
            "calendar": response.json(),
        },
        ensure_ascii=False,
    )


def _parse_appointment_time(value: Any, field: str) -> Time:
    if not isinstance(value, str):
        raise ValueError(f"{field} muss das Format HH:MM haben.")
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError as exc:
        raise ValueError(f"{field} muss das Format HH:MM haben.") from exc


def _parse_appointment_interval(
    date: Any,
    start: Any,
    end: Any,
) -> tuple[Date, Time, Time]:
    if not isinstance(date, str):
        raise ValueError("date muss das Format YYYY-MM-DD haben.")
    parsed_date = formatDate(date)

    if not isinstance(start, str) or not start.strip():
        raise ValueError("start muss eine nicht-leere Zeitangabe sein.")
    if not isinstance(end, str) or not end.strip():
        raise ValueError("end muss eine nicht-leere Zeitangabe sein.")
    start_time = _parse_appointment_time(start.strip(), "start")
    end_time = _parse_appointment_time(end.strip(), "end")
    if end_time <= start_time:
        raise ValueError("end muss nach start liegen.")

    return parsed_date, start_time, end_time


def _get_existing_appointments(date: Date) -> tuple[list[dict[str, Any]], bool]:
    url = f"{DATA_BASE_URL.rstrip('/')}/calendar/{date.isoformat()}.json"
    try:
        response = requests.get(url, timeout=15)
        if response.status_code != 404:
            response.raise_for_status()
    except requests.RequestException:
        appointments = []
        calendar_data_available = False
    else:
        if response.status_code == 404:
            appointments = []
            calendar_data_available = False
        else:
            calendar = response.json()
            if isinstance(calendar, dict):
                appointments = calendar.get("events")
            elif isinstance(calendar, list):
                appointments = calendar
            else:
                appointments = None
            if not isinstance(appointments, list) or not all(
                isinstance(appointment, dict) for appointment in appointments
            ):
                raise ValueError(
                    "Kalenderdaten enthalten keine gültige Ereignisliste."
                )
            calendar_data_available = True

    existing = [
        appointment
        for appointment in appointments
        if appointment.get("date", date.isoformat()) == date.isoformat()
    ]

    if CALENDAR_WRITE_FILE.exists():
        with CALENDAR_WRITE_FILE.open(encoding="utf-8") as calendar_file:
            for line_number, line in enumerate(calendar_file, start=1):
                if not line.strip():
                    continue
                try:
                    appointment = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Ungültiger Kalendereintrag in Zeile {line_number}."
                    ) from exc
                if not isinstance(appointment, dict):
                    raise ValueError(
                        f"Ungültiger Kalendereintrag in Zeile {line_number}."
                    )
                if appointment.get("date") == date.isoformat():
                    existing.append(appointment)

    return existing, calendar_data_available


def _find_conflict(
    date: Date,
    start: Time,
    end: Time,
) -> tuple[dict[str, Any] | None, bool]:
    existing_appointments, calendar_data_available = _get_existing_appointments(date)
    for appointment in existing_appointments:
        if appointment.get("all_day") is True:
            return appointment, calendar_data_available

        existing_start = _parse_appointment_time(
            appointment.get("start"),
            "Bestehender Terminstart",
        )
        existing_end = _parse_appointment_time(
            appointment.get("end"),
            "Bestehendes Terminende",
        )
        if existing_end <= existing_start:
            raise ValueError("Ein bestehender Termin hat eine ungültige Zeitspanne.")
        if start < existing_end and existing_start < end:
            return appointment, calendar_data_available

    return None, calendar_data_available


def _serialize_conflict(
    conflicting_appointment: dict[str, Any] | None,
) -> str | None:
    if conflicting_appointment is None:
        return None
    return json.dumps(
        {
            "created": False,
            "conflict": True,
            "message": "The appointment overlaps with an existing event.",
            "conflicting_appointment": conflicting_appointment,
        },
        ensure_ascii=False,
    )


def check_appointment_conflict(arguments: dict[str, Any]) -> str | None:
    parsed_date, start_time, end_time = _parse_appointment_interval(
        arguments.get("date"),
        arguments.get("start"),
        arguments.get("end"),
    )
    conflicting_appointment, _ = _find_conflict(
        parsed_date,
        start_time,
        end_time,
    )
    return _serialize_conflict(conflicting_appointment)



# -----------------------------------------------------
# Kalendereintrag erstellen (write)
# -----------------------------------------------------

def create_appointment(date: str, start: str, end: str, title: str) -> str:
    parsed_date, start_time, end_time = _parse_appointment_interval(
        date,
        start,
        end,
    )
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title muss ein nicht-leerer Titel sein.")

    appointment = {
        "date": parsed_date.isoformat(),
        "start": start.strip(),
        "end": end.strip(),
        "title": title.strip(),
    }

    conflicting_appointment, calendar_data_available = _find_conflict(
        parsed_date,
        start_time,
        end_time,
    )
    conflict_result = _serialize_conflict(conflicting_appointment)
    if conflict_result is not None:
        return conflict_result

    CALENDAR_WRITE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with CALENDAR_WRITE_FILE.open("a", encoding="utf-8") as calendar_file:
        calendar_file.write(json.dumps(appointment, ensure_ascii=False) + "\n")

    result = {
        "created": True,
        "appointment": appointment,
    }
    if not calendar_data_available:
        result["warning"] = (
            "Kalenderdaten der API konnten nicht abgerufen werden; "
            "Kollisionen wurden nur anhand lokaler Einträge geprüft."
        )

    return json.dumps(result, ensure_ascii=False)
