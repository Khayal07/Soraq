import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field

from app.services.filters import SearchFilters
from app.services.query_parser import SYSTEM_PROMPT, ParserName

PROMPT_ID = hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()[:8]


class Answer(BaseModel):
    query: str
    got: SearchFilters | None
    error: str | None = None
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0


class Run(BaseModel):
    """The answers of one parser to all cases, saved so that the report can be rebuilt."""

    parser: ParserName
    model: str | None = None
    prompt_id: str | None = PROMPT_ID
    settings: dict[str, str | float | None] = Field(default_factory=dict)
    date: str = Field(default_factory=lambda: date.today().isoformat())
    api_calls: int = 0
    refused_calls: int = 0
    complete: bool = False
    stopped: str | None = None
    answers: list[Answer] = Field(default_factory=list)

    @property
    def name(self) -> str:
        if self.model is None:
            return self.parser
        is_current = self.prompt_id == PROMPT_ID
        return self.model if is_current else f"{self.model}, earlier prompt {self.prompt_id}"

    @property
    def file_name(self) -> str:
        if self.model is None:
            return f"{self.parser}.json"
        return f"{re.sub(r'[^\w.-]+', '_', self.model)}__{self.prompt_id}.json"

    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        text = self.model_dump_json(indent=1) + "\n"
        (folder / self.file_name).write_text(text, encoding="utf-8", newline="\n")

    @classmethod
    def load(cls, path: Path) -> Self:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))
