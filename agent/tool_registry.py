from dataclasses import dataclass
from typing import Any, Callable

from .tools.calendar_tools import (
    CREATE_APPOINTMENT_TOOL,
    READ_CALENDAR_TOOL,
    check_appointment_conflict,
    create_appointment,
    get_calendar_day,
)
from .tools.connections_tool import (
    CONNECTIONS_TOOL,
    get_connections,
)
from .tools.notes_tools import (
    GET_NOTE_DETAILS_TOOL,
    GET_NOTES_LIST_TOOL,
    get_note_details,
    get_notes_list,
)
from .tools.weather_tool import (
    WEATHER_TOOL,
    get_weather_for_city_and_day,
)


@dataclass(frozen=True)
class ToolRegistration:
    spec: dict[str, Any]
    handler: Callable[..., str]
    irreversible: bool = False
    preflight: Callable[[dict[str, Any]], str | None] | None = None


_TOOL_REGISTRATIONS = (
    ToolRegistration(READ_CALENDAR_TOOL, get_calendar_day),
    ToolRegistration(
        CREATE_APPOINTMENT_TOOL,
        create_appointment,
        irreversible=True,
        preflight=check_appointment_conflict,
    ),
    ToolRegistration(WEATHER_TOOL, get_weather_for_city_and_day),
    ToolRegistration(CONNECTIONS_TOOL, get_connections),
    ToolRegistration(GET_NOTES_LIST_TOOL, get_notes_list),
    ToolRegistration(GET_NOTE_DETAILS_TOOL, get_note_details),
)

TOOL_REGISTRY: dict[str, ToolRegistration] = {}
for registration in _TOOL_REGISTRATIONS:
    tool_name = registration.spec["function"]["name"]
    if tool_name in TOOL_REGISTRY:
        raise ValueError(f"Duplicate tool name in registry: {tool_name}")
    TOOL_REGISTRY[tool_name] = registration

TOOL_SPECS = [registration.spec for registration in _TOOL_REGISTRATIONS]
