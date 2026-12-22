"""Logical operations each provider must offer, checked against the catalog actually visible.

Tool names are pinned here and verified at runtime. Atlassian's discover is natural-language search,
so it cannot resolve them. Its deferred operations are absent from the default tools/list, so the
catalog also includes the flat "?tools=all" list and they are invoked through executeRead/executeWrite.

Linear renamed its listed tools in 2026 (save_issue became CreateIssue and UpdateIssue) but still answers
the names pinned here. tools/list therefore cannot prove one absent: a pinned Linear tool that is not
listed is called with the arguments in _LINEAR_PROBES, and only the server's "tool not found" means missing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .client import McpClient, ToolResponse
from .errors import InvalidResponse, ToolFailed

DIRECT, DEFERRED_READ, DEFERRED_WRITE = "direct", "executeRead", "executeWrite"


@dataclass(frozen=True)
class Operation:
    name: str
    tool: str
    required: bool = True
    route: str = DIRECT


_OPERATIONS = {
    "linear": [
        Operation("read_issue", "get_issue"),
        Operation("search_issues", "list_issues"),
        Operation("create_issue", "save_issue"),
        Operation("update_issue", "save_issue"),
        Operation("transition_issue", "save_issue"),
        Operation("list_statuses", "list_issue_statuses"),
        Operation("read_comments", "list_comments"),
        Operation("add_comment", "save_comment"),
        Operation("read_dependencies", "get_issue"),
        Operation("create_dependencies", "save_issue", required=False),
        Operation("create_epic", "save_project", required=False),
        Operation("read_epic", "get_project"),
        Operation("list_epics", "list_projects"),
        Operation("read_team", "get_team"),
        Operation("list_labels", "list_issue_labels"),
        Operation("create_label", "save_issue_label"),
    ],
    "jira": [
        Operation("read_issue", "getJiraIssue"),
        Operation("search_issues", "searchJiraIssuesUsingJql"),
        Operation("create_issue", "createJiraIssue"),
        Operation("update_issue", "editJiraIssue"),
        Operation("transition_issue", "transitionJiraIssue"),
        Operation("list_transitions", "listJiraIssueTransitions", route=DEFERRED_READ),
        Operation("list_statuses", "listJiraStatuses", route=DEFERRED_READ),
        Operation("list_issue_types", "listJiraProjectIssueTypesMetadata", route=DEFERRED_READ),
        Operation("read_type_fields", "getJiraIssueTypeMetaWithFields", route=DEFERRED_READ),
        Operation("read_comments", "listJiraIssueComments"),
        Operation("add_comment", "addOrEditJiraIssueComment"),
        Operation("read_dependencies", "getJiraIssue"),
        Operation("create_dependencies", "createJiraIssueLink", required=False, route=DEFERRED_WRITE),
        Operation("create_epic", "createJiraIssue", required=False),
        Operation("list_projects", "listJiraProjects", required=False, route=DEFERRED_READ),
    ],
}


_NIL = "00000000-0000-0000-0000-000000000000"
# Arguments that show whether a tool exists without changing anything. Write tools get two independent
# guards: a value of the wrong type, which fails validation, and the id of an item that cannot exist.
_LINEAR_PROBES: dict[str, dict[str, Any]] = {
    "get_issue": {}, "get_project": {}, "get_team": {}, "list_comments": {}, "list_issue_statuses": {},
    "list_issues": {"limit": 1}, "list_projects": {"limit": 1}, "list_issue_labels": {"limit": 1},
    "save_issue": {"id": _NIL, "title": 0},
    "save_project": {"id": _NIL, "name": 0},
    "save_comment": {"issueId": _NIL, "body": 0},
    "save_issue_label": {"teamId": _NIL, "name": 0},
}


def operations(provider: str) -> list[Operation]:
    return _OPERATIONS[provider]


def operation(provider: str, name: str) -> Operation:
    return next(op for op in _OPERATIONS[provider] if op.name == name)


def is_available(op: Operation, catalog: set[str]) -> bool:
    return op.tool in catalog and (op.route == DIRECT or op.route in catalog)


def _probe(client: McpClient, tool: str, extra: dict[str, Any]) -> str | None:
    """Return the tool's complaint about the probe arguments ("" if it had none), or None without such a tool."""
    try:
        client.call(tool, {**_LINEAR_PROBES[tool], **extra}, retry_safe=True)
    except (InvalidResponse, ToolFailed) as exc:
        name = re.escape(tool)
        if re.search(rf"\btool:? '?{name}'? not found|unknown tool:? '?{name}\b", str(exc), re.IGNORECASE):
            return None
        if isinstance(exc, InvalidResponse):
            raise  # a protocol failure proves neither presence nor absence
        return str(exc)
    return ""


def answers_unlisted(client: McpClient, op: Operation) -> bool:
    """Whether the server still answers this tool although its catalog does not list it."""
    return op.tool in _LINEAR_PROBES and _probe(client, op.tool, {}) is not None


def unlisted_accepts(client: McpClient, op: Operation, argument: str) -> bool:
    """Whether an unlisted tool knows a text argument: only then does its validation reject a number for it."""
    if op.tool not in _LINEAR_PROBES:
        return False
    complaint = _probe(client, op.tool, {argument: 0})
    return bool(complaint and re.search(rf"\b{re.escape(argument)}: Invalid input", complaint))


def discover_catalog(provider: str, url: str, credential: Any, client: McpClient) -> set[str]:
    """Return every tool name visible to this identity. `client` is connected to url."""
    names = {tool.name for tool in client.list_tools()}
    if provider == "jira":
        separator = "&" if "?" in url else "?"
        with McpClient(f"{url}{separator}tools=all", credential) as flat:
            names |= {tool.name for tool in flat.list_tools()}
    return names


def invoke(client: McpClient, op: Operation, arguments: dict[str, Any], *, cloud_id: str | None = None,
           retry_safe: bool = False) -> ToolResponse:
    if op.route == DIRECT:
        return client.call(op.tool, arguments, retry_safe=retry_safe)
    return client.call(op.route, {"cloudId": cloud_id, "name": op.tool, "inputs": arguments}, retry_safe=retry_safe)
