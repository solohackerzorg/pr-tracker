"""Cycle 7: error handling, duplicate authors, markdown export, version."""
import io
import json
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest import mock

import pytest

from pr_tracker import cli, github
from pr_tracker.core import PullRequest, markdown_report

NOW = datetime.now(timezone.utc)


def _node(number, **over):
    node = {"number": number, "title": f"PR {number}",
            "url": f"https://github.com/a/b/pull/{number}",
            "isDraft": False, "updatedAt": "2026-12-29T00:00:00Z",
            "comments": {"totalCount": 0}, "reviewDecision": None,
            "repository": {"nameWithOwner": "a/b"},
            "commits": {"nodes": []}}
    node.update(over)
    return node


def _page(nodes):
    return json.dumps({"data": {"search": {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": nodes}}}).encode()


def test_double_at_username_rejected():
    with pytest.raises(ValueError):
        github.validate_username("@@alice")
    assert github.validate_username("@alice") == "alice"


def test_http_rate_limit_error_is_clear_and_token_free():
    err = urllib.error.HTTPError(
        "https://api.github.com/graphql", 403, "Forbidden",
        hdrs={"Retry-After": "120"}, fp=io.BytesIO(b"{}"))
    with mock.patch.object(github.urllib.request, "urlopen", side_effect=err):
        with pytest.raises(RuntimeError) as exc:
            github.fetch("alice", token="secret-token-value")
    msg = str(exc.value)
    assert "403" in msg and "rate limit" in msg.lower()
    assert "120" in msg
    assert "secret-token-value" not in msg


def test_http_401_says_check_token():
    err = urllib.error.HTTPError(
        "https://api.github.com/graphql", 401, "Unauthorized",
        hdrs={}, fp=io.BytesIO(b"{}"))
    with mock.patch.object(github.urllib.request, "urlopen", side_effect=err):
        with pytest.raises(RuntimeError) as exc:
            github.fetch("alice", token="secret-token-value")
    assert "GITHUB_TOKEN" in str(exc.value)
    assert "secret-token-value" not in str(exc.value)


def test_graphql_error_without_message_does_not_crash():
    body = json.dumps({"errors": [{"type": "RATE_LIMITED"}]}).encode()
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(body)):
        with pytest.raises(RuntimeError):
            github.fetch("alice", token="x")


def test_non_json_response_is_runtime_error():
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(b"<html>oops</html>")):
        with pytest.raises(RuntimeError):
            github.fetch("alice", token="x")


def test_malformed_nodes_do_not_crash_fetch():
    nodes = [_node(1, repository=None, comments=None),
             _node(2, updatedAt="not-a-date", createdAt="2026-12-20T00:00:00Z"),
             _node(3, updatedAt=None, createdAt=None),
             {"number": 4}]  # no url at all
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(_page(nodes))):
        prs = github.fetch("alice", token="x")
    numbers = [p.number for p in prs]
    assert 2 in numbers          # falls back to createdAt
    assert 4 not in numbers      # unusable node skipped, no crash


def test_cli_dedupes_authors_case_insensitively(capsys):
    pr = PullRequest("a/b", 1, "Fix", "https://example.com/1", NOW,
                     author="alice")
    with mock.patch.object(cli, "fetch", return_value=[pr]) as fetch:
        rc = cli.main(["alice", "Alice", "@alice", "--json"])
    assert rc == 0
    assert fetch.call_count == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["authors"] == ["alice"]
    assert len(payload["pull_requests"]) == 1


def test_markdown_report_escapes_titles_and_lists_prs():
    pr = PullRequest("a/b", 7, "Fix | pipe\nnewline", "https://example.com/7",
                     NOW - timedelta(days=9), author="alice", comments=2)
    md = markdown_report(["alice"], [pr], [pr])
    assert "# PR Tracker report" in md
    assert "a/b#7" in md
    assert "Fix \\| pipe newline" in md
    assert "https://example.com/7" in md
    assert "stale" in md


def test_cli_markdown_flag(capsys):
    pr = PullRequest("a/b", 1, "Fix", "https://example.com/1", NOW,
                     author="alice")
    with mock.patch.object(cli, "fetch", return_value=[pr]):
        rc = cli.main(["alice", "--markdown"])
    assert rc == 0
    assert "# PR Tracker report" in capsys.readouterr().out


def test_cli_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "pr-tracker" in capsys.readouterr().out
