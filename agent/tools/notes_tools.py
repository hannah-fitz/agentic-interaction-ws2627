import json
from pathlib import PurePosixPath
from urllib.parse import quote

import requests

from ..config import DATA_BASE_URL


GET_NOTES_LIST_TOOL_NAME = "get_notes_list"
GET_NOTE_DETAILS_TOOL_NAME = "get_note_details"

GET_NOTES_LIST_TOOL = {
    "type": "function",
    "function": {
        "name": GET_NOTES_LIST_TOOL_NAME,
        "description": (
            "Lädt alle Notizen oder filtert sie optional nach Titel. "
            "Verwende dieses Tool, um Notizen anhand ihres Titels zu finden."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": (
                        "Optionaler Titel oder Titelteil zur Suche. "
                        "Ohne title werden alle Notizen zurückgegeben."
                    ),
                }
            },
            "additionalProperties": False,
        },
        "strict": False,
    },
}

GET_NOTE_DETAILS_TOOL = {
    "type": "function",
    "function": {
        "name": GET_NOTE_DETAILS_TOOL_NAME,
        "description": (
            "Lädt den vollständigen Inhalt einer Notiz anhand des path-Felds "
            "aus der Notizenliste."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Der path einer Notiz aus get_notes_list.",
                }
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "strict": True,
    },
}


def get_notes_list(title: str | None = None) -> str:
    url = f"{DATA_BASE_URL.rstrip('/')}/notes/index.json"
    response = requests.get(url, timeout=15)

    if response.status_code == 404:
        return json.dumps(
            {"available": False, "notes": []},
            ensure_ascii=False,
        )

    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("notes"), list):
        raise ValueError("Die Notizenliste enthält kein gültiges notes-Array.")

    notes = payload["notes"]
    if not all(
        isinstance(note, dict) and isinstance(note.get("title"), str)
        for note in notes
    ):
        raise ValueError("Ein Notizeneintrag enthält keinen gültigen Titel.")

    if title is not None:
        if not isinstance(title, str):
            raise ValueError("title muss eine Zeichenkette sein.")
        title_query = title.strip().casefold()
        if title_query:
            notes = [
                note
                for note in notes
                if isinstance(note, dict)
                and isinstance(note.get("title"), str)
                and title_query in note["title"].casefold()
            ]

    return json.dumps(
        {"available": True, "notes": notes},
        ensure_ascii=False,
    )


def get_note_details(path: str) -> str:
    if not isinstance(path, str):
        raise ValueError("path muss ein Notizenpfad aus der Notizenliste sein.")

    note_path = PurePosixPath(path)
    if (
        "\\" in path
        or str(note_path) != path
        or len(note_path.parts) != 2
        or note_path.parts[0] != "notes"
        or note_path.suffix != ".md"
    ):
        raise ValueError("path muss ein Notizenpfad aus der Notizenliste sein.")

    url = f"{DATA_BASE_URL.rstrip('/')}/{quote(path, safe='/-._')}"
    response = requests.get(url, timeout=15)

    if response.status_code == 404:
        return json.dumps(
            {"available": False, "path": path},
            ensure_ascii=False,
        )

    response.raise_for_status()
    return json.dumps(
        {
            "available": True,
            "path": path,
            "content": response.text,
        },
        ensure_ascii=False,
    )
