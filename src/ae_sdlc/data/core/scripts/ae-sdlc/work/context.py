"""Shared deterministic context projection; never truncate the executable specification."""
from __future__ import annotations

from dataclasses import replace

from .models import WorkComment

DEFAULT_COMMENT_CHARS = 2000
DEFAULT_COMMENT_TOTAL_CHARS = 12000
_TRUNCATED = "… [truncated]"


def bound_comments(
    comments: list[WorkComment],
    max_chars: int = DEFAULT_COMMENT_CHARS,
    total_chars: int = DEFAULT_COMMENT_TOTAL_CHARS,
) -> tuple[list[WorkComment], int, int]:
    """Prioritize recent comments, return oldest-first; report omitted/clipped counts.

    The budget is characters of comment bodies (including truncation markers), not tokens
    or the full prompt. No semantic filtering and no mutations of source objects.
    """
    remaining = max(0, total_chars)
    selected: list[WorkComment] = []
    clipped = 0
    for comment in reversed(comments):
        allowance = min(max(0, max_chars), remaining)
        body = comment.body
        if len(body) > allowance:
            if allowance <= len(_TRUNCATED):
                break
            body = body[:allowance - len(_TRUNCATED)] + _TRUNCATED
            clipped += 1
        selected.append(replace(comment, body=body))
        remaining -= len(body)
    return list(reversed(selected)), len(comments) - len(selected), clipped
