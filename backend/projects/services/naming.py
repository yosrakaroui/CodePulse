import re
import unicodedata

MAX_PROJECT_NAME_LENGTH = 120

_WHITESPACE = re.compile(r"\s+")


def sanitize_project_name(value: str, fallback: str) -> str:
    text = unicodedata.normalize("NFC", value or "")
    text = "".join(ch for ch in text if not unicodedata.category(ch).startswith("C"))
    text = _WHITESPACE.sub(" ", text).strip()
    return text[:MAX_PROJECT_NAME_LENGTH].strip() or fallback
