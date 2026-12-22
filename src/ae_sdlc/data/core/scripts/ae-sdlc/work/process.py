"""Run agent CLIs and harness commands so that a time limit or a signal never leaves an agent behind.

An agent runs in its own session. When it exits, exceeds its limit or the runner is interrupted, its whole
process group is stopped. Only a process that moved itself to another session escapes that.
"""
from __future__ import annotations

import codecs
import os
import selectors
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

STOP_GRACE_SECONDS = 5.0    # between SIGTERM and SIGKILL
DRAIN_SECONDS = 5.0         # how long output is still read after the agent itself exited
REPEAT_SECONDS = 2.0        # one Ctrl-C can arrive twice: from the terminal and from a parent process
_POLL_SECONDS = 0.2
_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)

_agent_timeout: ContextVar[float | None] = ContextVar("agent_timeout", default=None)


@contextmanager
def agent_timeout(seconds: float | None) -> Iterator[None]:
    """Limit every `run_agent` call in this block. None or 0 means no limit."""
    token = _agent_timeout.set(seconds or None)
    try:
        yield
    finally:
        _agent_timeout.reset(token)


@contextmanager
def _handling(handler: Callable) -> Iterator[None]:
    """Install `handler`, leaving alone a signal the caller ignores (nohup, a background shell job)."""
    previous = {}
    try:
        for signum in _SIGNALS:
            current = signal.getsignal(signum)
            if current not in (signal.SIG_IGN, None):
                previous[signum] = current
                signal.signal(signum, handler)
        yield
    finally:
        for signum, current in previous.items():
            signal.signal(signum, current)


def _in_main_thread() -> bool:
    return threading.current_thread() is threading.main_thread()


@contextmanager
def interruptible() -> Iterator[None]:
    """Raise KeyboardInterrupt on SIGINT, SIGTERM and SIGHUP, so that every one of them runs the same cleanup."""
    already = any(getattr(signal.getsignal(s), "raises_interrupt", False) for s in _SIGNALS)
    if already or not _in_main_thread():
        yield
        return
    first: float | None = None

    def interrupt(signum, _frame):
        nonlocal first
        now = time.monotonic()
        if first is not None and now - first < REPEAT_SECONDS:
            return
        first = now
        raise KeyboardInterrupt(signal.Signals(signum).name)

    interrupt.raises_interrupt = True
    with _handling(interrupt):
        yield


def _signal_group(pgid: int, signum: int) -> bool:
    """Signal a process group; False when nothing is left in it."""
    try:
        os.killpg(pgid, signum)
    except (ProcessLookupError, PermissionError):  # macOS reports a group of zombies as EPERM
        return False
    return True


def _stop_group(proc: subprocess.Popen) -> None:
    try:
        alive = _signal_group(proc.pid, signal.SIGTERM)
        deadline = time.monotonic() + STOP_GRACE_SECONDS
        while alive and time.monotonic() < deadline:
            proc.poll()  # reap the leader, or it keeps the group alive as a zombie
            alive = _signal_group(proc.pid, 0)
            if alive:
                time.sleep(0.05)
    finally:
        _signal_group(proc.pid, signal.SIGKILL)
        try:
            proc.wait(timeout=STOP_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            pass


def _read_output(proc: subprocess.Popen, limit: float | None, feed: Callable[[bytes], None]) -> None:
    """Read stdout until it closes, the agent exits and its children keep it open, or the limit passes."""
    assert proc.stdout is not None
    fd = proc.stdout.fileno()
    deadline = None if limit is None else time.monotonic() + limit
    exited: float | None = None
    with selectors.DefaultSelector() as selector:
        selector.register(fd, selectors.EVENT_READ)
        while True:
            if exited is None and proc.poll() is not None:
                exited = time.monotonic()
            now = time.monotonic()
            if exited is not None and now - exited > DRAIN_SECONDS:
                return
            if exited is None and deadline is not None and now >= deadline:
                raise subprocess.TimeoutExpired(proc.args, limit)
            if selector.select(_POLL_SECONDS):
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                feed(chunk)
    proc.wait(None if deadline is None else max(0.0, deadline - time.monotonic()))


def run_agent(cmd: list[str], cwd: Path, on_line: Callable[[str], None] | None = None) -> subprocess.CompletedProcess:
    """Run one headless agent CLI and return its exit code and stdout.

    With `on_line` each output line is passed on and nothing is retained. Raises subprocess.TimeoutExpired
    past the limit set by `agent_timeout`, and KeyboardInterrupt on a signal; the agent is stopped first.
    """
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    kept: list[str] = []
    partial = ""

    def feed(chunk: bytes, final: bool = False) -> None:
        nonlocal partial
        text = decoder.decode(chunk, final)
        if on_line is None:
            kept.append(text)
            return
        *lines, partial = (partial + text).split("\n")
        for line in lines:
            on_line(line)
        if final and partial:
            on_line(partial)

    with interruptible():
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                start_new_session=True)
        try:
            _read_output(proc, _agent_timeout.get(), feed)
        finally:
            _stop_group(proc)
            proc.stdout.close()
    feed(b"", final=True)
    return subprocess.CompletedProcess(cmd, proc.returncode, "".join(kept))


def run_command(cmd: list[str], cwd: Path | None = None) -> int:
    """Run another harness command in the foreground and wait for it, also when interrupted.

    subprocess.run kills its child soon after Ctrl-C, which would cut off the cleanup of a running workflow.
    SIGTERM and SIGHUP are forwarded. The terminal already sends Ctrl-C to the child.
    """
    proc: subprocess.Popen | None = None
    early: list[int] = []

    def forward(signum, _frame):
        if signum == signal.SIGINT:
            return
        if proc is None:
            early.append(signum)
        else:
            proc.send_signal(signum)

    if not _in_main_thread():
        return subprocess.run(cmd, cwd=cwd).returncode
    with _handling(forward):
        proc = subprocess.Popen(cmd, cwd=cwd)
        for signum in early:
            proc.send_signal(signum)
        code = proc.wait()
    return code if code >= 0 else 128 - code
