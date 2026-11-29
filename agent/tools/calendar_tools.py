import json
from datetime import date as Date
from pathlib import Path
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



# -----------------------------------------------------
# Kalendereintrag erstellen (write)
# -----------------------------------------------------

def create_appointment(date: str, start: str, end: str, title: str) -> str:
    parsed_date = formatDate(date)

    if not isinstance(start, str) or not start.strip():
        raise ValueError("start muss eine nicht-leere Zeitangabe sein.")
    if not isinstance(end, str) or not end.strip():
        raise ValueError("end muss eine nicht-leere Zeitangabe sein.")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title muss ein nicht-leerer Titel sein.")

    appointment = {
        "date": parsed_date.isoformat(),
        "start": start.strip(),
        "end": end.strip(),
        "title": title.strip(),
    }

    CALENDAR_WRITE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with CALENDAR_WRITE_FILE.open("a", encoding="utf-8") as calendar_file:
        calendar_file.write(json.dumps(appointment, ensure_ascii=False) + "\n")

    return json.dumps(
        {
            "created": True,
            "appointment": appointment,
        },
        ensure_ascii=False,
    )
