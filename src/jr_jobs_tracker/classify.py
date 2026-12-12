"""Pure classification rules: seniority, work modality and LGPD redaction of titles.

Labels are curated by the board maintainers, so they win over the title. The title is
matched without case or accents, on word boundaries, so "Juniores" or "Jrsoft" do not count.
"""

import re
import unicodedata
from collections.abc import Iterable

from jr_jobs_tracker.models import Level, Modality

REDACTED = "[redigido]"

_LEVEL_LABELS = {
    "junior": Level.JUNIOR,
    "estagio": Level.ESTAGIO,
    "estagiario": Level.ESTAGIO,
    "estagiaria": Level.ESTAGIO,
    "trainee": Level.TRAINEE,
}
# Order matters only when one title carries two signals: the narrower one wins.
_LEVEL_TITLE = (
    (Level.ESTAGIO, re.compile(r"\bestagi(?:o|ario|aria)\b")),
    (Level.TRAINEE, re.compile(r"\btrainee\b")),
    (Level.JUNIOR, re.compile(r"\b(?:junior|jr)\b|\bearly career\b")),
)

_MODALITY_LABELS = {
    "remoto": Modality.REMOTO,
    "hibrido": Modality.HIBRIDO,
    "presencial": Modality.PRESENCIAL,
}
# Hybrid first: "Híbrido" titles often also say remote days, never the other way round.
_MODALITY_TITLE = (
    (Modality.HIBRIDO, re.compile(r"\bhibrido\b|\bhybrid\b")),
    (Modality.REMOTO, re.compile(r"\bremot[oa]\b|\bremote\b|\bhome office\b")),
    (Modality.PRESENCIAL, re.compile(r"\bpresencial\b|\bon-?site\b")),
)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Brazilian phone: optional +55, 2-digit area code, optional 9th digit (often written apart,
# "9 8765-4321"), 8 digits; groups split by space, dash or dot.
_PHONE = re.compile(
    r"(?<!\d)(?:\+?55[\s.-]?)?(?:\(\d{2}\)|\d{2})[\s.-]?(?:9[\s.-]?)?\d{4}[\s.-]?\d{4}(?!\d)"
)


def normalize(text: str) -> str:
    """Casefold and strip accents: "Estágio" -> "estagio"."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold().strip()


def classify_level(labels: Iterable[str], title: str) -> Level | None:
    """Entry-level seniority of an opening, or None when it is not entry level."""
    found = {_LEVEL_LABELS[n] for n in map(normalize, labels) if n in _LEVEL_LABELS}
    for level, _ in _LEVEL_TITLE:
        if level in found:
            return level
    text = normalize(title)
    for level, pattern in _LEVEL_TITLE:
        if pattern.search(text):
            return level
    return None


def classify_modality(labels: Iterable[str], title: str) -> Modality:
    found = {_MODALITY_LABELS[n] for n in map(normalize, labels) if n in _MODALITY_LABELS}
    for modality, _ in _MODALITY_TITLE:
        if modality in found:
            return modality
    text = normalize(title)
    for modality, pattern in _MODALITY_TITLE:
        if pattern.search(text):
            return modality
    return Modality.NAO_INFORMADO


def redact(title: str) -> str:
    """Replace e-mail addresses and Brazilian phone numbers (personal data, LGPD)."""
    return _PHONE.sub(REDACTED, _EMAIL.sub(REDACTED, title))
