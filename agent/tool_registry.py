from dataclasses import dataclass
from typing import Any, Callable

from .tools.calendar_tools import (
    CREATE_APPOINTMENT_TOOL,
    READ_CALENDAR_TOOL,
    create_appointment,
    get_calendar_day,
)
from .tools.connections_tool import (
    CONNECTIONS_TOOL,
    get_connections,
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


_TOOL_REGISTRATIONS = (
    ToolRegistration(READ_CALENDAR_TOOL, get_calendar_day),
    ToolRegistration(CREATE_APPOINTMENT_TOOL, create_appointment, irreversible=True),
    ToolRegistration(WEATHER_TOOL, get_weather_for_city_and_day),
    ToolRegistration(CONNECTIONS_TOOL, get_connections),
)

TOOL_REGISTRY: dict[str, ToolRegistration] = {}
for registration in _TOOL_REGISTRATIONS:
    tool_name = registration.spec["function"]["name"]
    if tool_name in TOOL_REGISTRY:
        raise ValueError(f"Duplicate tool name in registry: {tool_name}")
    TOOL_REGISTRY[tool_name] = registration

TOOL_SPECS = [registration.spec for registration in _TOOL_REGISTRATIONS]
