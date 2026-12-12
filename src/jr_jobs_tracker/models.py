"""Domain model."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Level(StrEnum):
    JUNIOR = "junior"
    ESTAGIO = "estagio"
    TRAINEE = "trainee"


class Modality(StrEnum):
    REMOTO = "remoto"
    HIBRIDO = "hibrido"
    PRESENCIAL = "presencial"
    NAO_INFORMADO = "nao_informado"


@dataclass(frozen=True, slots=True)
class Job:
    """An entry-level opening. ``first_seen`` is the day this tracker first saw it."""

    source: str
    number: int
    title: str
    url: str
    level: Level
    modality: Modality
    created_at: date
    first_seen: date

    @property
    def key(self) -> str:
        return f"{self.source}#{self.number}"
