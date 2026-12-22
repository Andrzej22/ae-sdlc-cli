"""Optional commits of accepted work, made by the runner on the branch the operator checked out.

The run starts from a clean tree, so everything in a commit comes from this run. Nothing is pushed, no branch
is created, and commit hooks and signing apply as usual.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

_GIT_TIMEOUT_SECONDS = 600  # a commit hook or a signing prompt must not hang the run
_MAX_LISTED = 10
_MAX_SUBJECT = 100
_MAX_ERROR = 2000


class CommitError(Exception):
    pass


class RunCommits:
    def __init__(self, root: Path):
        """Refuse a checkout whose commits could mix in other work or be lost."""
        self.root = root
        self.branch = self._branch()
        if self.branch is None:
            raise CommitError("commit.per_spec needs a git checkout on a branch, not a detached HEAD")
        self.head = self._head()
        if self.head is None:
            raise CommitError("commit.per_spec needs a branch with at least one commit")
        self._require("var", "GIT_AUTHOR_IDENT")
        self._require("var", "GIT_COMMITTER_IDENT")
        if self._git("check-ignore", "-q", ".ae-sdlc-runtime/runs").returncode != 0:
            raise CommitError("commit.per_spec needs .ae-sdlc-runtime/ in .gitignore")
        dirty = self._require("status", "--porcelain").splitlines()
        if dirty:
            listed = "\n".join(f"  {line}" for line in dirty[:_MAX_LISTED])
            more = f"\n  ... {len(dirty) - _MAX_LISTED} more" if len(dirty) > _MAX_LISTED else ""
            raise CommitError("commit.per_spec needs a clean working tree, so that a commit holds only the work of "
                              f"this run. Commit or stash these first:\n{listed}{more}")

    def commit(self, subject: str, body: str = "", path: str | None = None) -> str | None:
        """Commit the project, or only `path`. Return the new HEAD, or None when there was nothing to commit.

        Commits the agent made itself also move HEAD and are returned the same way.
        """
        if self._branch() != self.branch:
            raise CommitError(f"the checked-out branch is no longer {self.branch}")
        message = " ".join(subject.split())[:_MAX_SUBJECT]
        if body.strip():
            message += f"\n\n{body.strip()}"
        only = ["--", path] if path else []
        self._require("add", "--all", "--", path or ".")
        if self._git("diff", "--cached", "--quiet", *only).returncode != 0:
            self._require("commit", "--quiet", "-m", message, *only)
        before, self.head = self.head, self._head()
        return self.head if self.head != before else None

    def _branch(self) -> str | None:
        return self._git("symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip() or None

    def _head(self) -> str | None:
        return self._git("rev-parse", "--verify", "--quiet", "HEAD").stdout.strip() or None

    def _require(self, *args: str) -> str:
        proc = self._git(*args)
        if proc.returncode != 0:
            detail = (proc.stderr.strip() or proc.stdout.strip())[-_MAX_ERROR:]
            raise CommitError(f"git {args[0]} failed: {detail or f'exit {proc.returncode}'}")
        return proc.stdout

    def _git(self, *args: str) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(["git", *args], cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, errors="replace", timeout=_GIT_TIMEOUT_SECONDS,
                                  env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true"})
        except subprocess.TimeoutExpired:
            raise CommitError(f"git {args[0]} did not finish within {_GIT_TIMEOUT_SECONDS}s") from None
        except OSError as exc:
            raise CommitError(f"git could not run: {exc}") from None
