from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RunContext:
    run_id: str
    log_file: Path
    condition: str | None
    model: str
    origin: str = "requested"
    signal: str | None = None
