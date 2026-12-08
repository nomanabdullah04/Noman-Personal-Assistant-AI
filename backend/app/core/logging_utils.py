"""Logging configuration with automatic redaction of tokens and sensitive values."""

import logging
import re

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._-]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\b(?:gsk_|sk-|tvly-|EAAG)[A-Za-z0-9_-]{8,}"), "[REDACTED_TOKEN]"),
    (
        re.compile(
            r"((?:password|secret|token|api_key|app_secret|jwt_secret)\s*[=:]\s*)([^\s,;]+)",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(r"(sha256=)[0-9a-f]{16,}", re.IGNORECASE),
        r"\1[REDACTED_SIG]",
    ),
)


def redact_sensitive_text(text: str) -> str:
    """Scrub secret tokens, signatures, and password assignments from log strings."""
    cleaned = text
    for pattern, replacement in _REDACTION_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


class SensitiveDataLogFilter(logging.Filter):
    """Logging filter that redacts secrets before records are emitted."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_secure_logging(level: str = "INFO") -> None:
    """Configure application logging with sensitive-data redaction attached."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    if not root_logger.handlers:
        logging.basicConfig(level=numeric_level)

    redactor = SensitiveDataLogFilter()
    for handler in root_logger.handlers:
        if not any(isinstance(f, SensitiveDataLogFilter) for f in handler.filters):
            handler.addFilter(redactor)
