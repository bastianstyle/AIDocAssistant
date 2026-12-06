"""Structured logging configuration with secret/credential redaction."""

import logging
import re
import sys

_REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{10,}\b"), "sk-[REDACTED]"),
    (
        re.compile(r"(postgresql(?:\+\w+)?://[^:/@\s]+:)([^@\s]+)(@)", re.IGNORECASE),
        r"\1[REDACTED]\3",
    ),
]


def redact_sensitive_text(message: str) -> str:
    """Mask bearer tokens, API keys, and DB passwords in log messages."""
    sanitized = message
    for pattern, replacement in _REDACTION_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


class SensitiveDataFilter(logging.Filter):
    """Logging filter that scrubs credentials from formatted log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            rendered = record.getMessage()
            scrubbed = redact_sensitive_text(rendered)
            if scrubbed != rendered:
                record.msg = scrubbed
                record.args = ()
        return True


def configure_logging(debug: bool = False) -> None:
    """Configure root application logging format, level, and secret filter."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    root_logger = logging.getLogger()
    redaction_filter = SensitiveDataFilter()
    for handler in root_logger.handlers:
        handler.addFilter(redaction_filter)
