"""PII redaction before sending resume or user text to any external LLM."""

import re

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3,5}\)?[-.\s]?)?\d{3,5}[-.\s]?\d{4}\b"
)
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
LINKEDIN_GITHUB_RE = re.compile(
    r"\b(?:linkedin\.com/in/|github\.com/)[A-Za-z0-9_.-]+\b", re.IGNORECASE
)
ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,30}\s+"
    r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Nagar|Colony|Sector)\b",
    re.IGNORECASE,
)
PIN_ZIP_RE = re.compile(r"\b\d{5,6}\b")


def redact_pii(text: str, *, person_name: str | None = None) -> str:
    """Redact personal identifiers (name, email, phone, address, links) from text."""
    redacted = EMAIL_RE.sub("[EMAIL]", text)
    redacted = URL_RE.sub("[LINK]", redacted)
    redacted = LINKEDIN_GITHUB_RE.sub("[LINK]", redacted)
    redacted = PHONE_RE.sub("[PHONE]", redacted)
    redacted = ADDRESS_RE.sub("[ADDRESS]", redacted)
    redacted = PIN_ZIP_RE.sub("[PIN]", redacted)
    if person_name:
        tokens = [t.strip() for t in person_name.split() if len(t.strip()) >= 2]
        for token in tokens:
            redacted = re.sub(rf"\b{re.escape(token)}\b", "[NAME]", redacted, flags=re.IGNORECASE)
    return redacted
