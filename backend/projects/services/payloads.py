from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ImportedFile:
    path: str
    language: str
    size: int
    sha256: str
    content: str
