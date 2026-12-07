"""Regression tests for bounded execution context."""
from __future__ import annotations


def test_comment_budget_preserves_latest_and_reports_loss(load_store):
    from work.context import bound_comments
    from work.models import WorkComment

    comments = [WorkComment(str(i), "SPEC-1", "dev", "x" * 40, "2026-01-01") for i in range(4)]
    result, omitted, clipped = bound_comments(comments, max_chars=30, total_chars=60)
    assert [c.id for c in result] == ["2", "3"]
    assert sum(len(c.body) for c in result) == 60
    assert omitted == 2 and clipped == 2
    assert all(c.body.endswith("[truncated]") for c in result)
    assert all(len(c.body) == 40 for c in comments)


def test_no_budget_means_no_comment_bodies(load_store):
    from work.context import bound_comments
    from work.models import WorkComment

    comments = [WorkComment("1", "SPEC-1", "dev", "decision", "2026-01-01")]
    assert bound_comments(comments, total_chars=0) == ([], 1, 0)
