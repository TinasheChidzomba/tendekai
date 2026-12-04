"""Remove personal details before any text is sent to an AI model,
and mask PINs that a user types by mistake."""
import re

PATTERNS = [
    (re.compile(r"(?:\+?263|0)7[1-8]\d{7}\b"), "[PHONE]"),                 # Zimbabwe mobile numbers
    (re.compile(r"\b\d{2}[-\s]?\d{6,7}[-\s]?[A-Z][-\s]?\d{2}\b"), "[NATIONAL_ID]"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[CARD_OR_ACCOUNT]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[EMAIL]"),
]

PIN_NEAR = re.compile(r"(?i)\b(pin|otp|password|passcode|phasiwedi)\b\D{0,20}(\d{4,6})\b")


def redact(text: str) -> str:
    out = text or ""
    for pattern, token in PATTERNS:
        out = pattern.sub(token, out)
    return out


def mask_pins(text: str):
    """Return (masked_text, found). '1234' after the word PIN becomes '****'."""
    found = bool(PIN_NEAR.search(text or ""))
    masked = PIN_NEAR.sub(lambda m: m.group(0).replace(m.group(2), "*" * len(m.group(2))), text or "")
    return masked, found
