"""Conversational query rewriting for multi-turn RAG retrieval."""

import re

_FOLLOWUP_MARKERS = {
    "it",
    "its",
    "they",
    "them",
    "their",
    "that",
    "this",
    "those",
    "these",
    "he",
    "she",
    "itu",
    "ini",
    "tersebut",
    "nya",
    "mereka",
    "berapa",
    "kapan",
    "bagaimana",
}

_WORD_RE = re.compile(r"[a-z0-9_-]+", re.IGNORECASE)


def needs_conversational_rewrite(question: str) -> bool:
    """Detect whether a question relies on prior conversational context."""
    tokens = [tok.lower() for tok in _WORD_RE.findall(question)]
    if not tokens:
        return False
    if len(tokens) <= 5:
        return True
    return any(tok in _FOLLOWUP_MARKERS for tok in tokens)


def rewrite_conversational_query(
    *,
    question: str,
    prior_user_questions: list[str],
) -> tuple[str, bool]:
    """Expand a follow-up question with recent user turn context for retrieval."""
    cleaned = question.strip()
    if not prior_user_questions or not needs_conversational_rewrite(cleaned):
        return cleaned, False

    previous_context = " ".join(
        q.strip() for q in prior_user_questions[-2:] if q.strip()
    )
    if not previous_context:
        return cleaned, False

    expanded = f"{previous_context} — {cleaned}"
    return expanded[:1000], True
