"""Offline tests for the GraphQL fetcher: validation and pagination."""
import io
import json
from unittest import mock

import pytest

from pr_tracker import github


def _page(nodes, has_next=False, cursor=None):
    return json.dumps({"data": {"search": {
        "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
        "nodes": nodes}}}).encode()


def _node(number):
    return {"number": number, "title": f"PR {number}",
            "url": f"https://github.com/a/b/pull/{number}",
            "isDraft": False, "updatedAt": "2026-12-29T00:00:00Z",
            "comments": {"totalCount": 0}, "reviewDecision": None,
            "repository": {"nameWithOwner": "a/b"},
            "commits": {"nodes": [{"commit": {"statusCheckRollup": None}}]}}


def test_author_injection_rejected():
    with pytest.raises(ValueError):
        github.fetch("victim is:merged", token="t")
    with pytest.raises(ValueError):
        github.fetch("-bad-", token="t")
    with pytest.raises(ValueError):
        github.fetch("a--b", token="t")


def test_pagination_follows_cursor_beyond_100():
    pages = [_page([_node(i) for i in range(100)], True, "cursor1"),
             _page([_node(100), _node(101)])]
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(json.loads(req.data))
        return io.BytesIO(pages[len(calls) - 1])

    with mock.patch.object(github.urllib.request, "urlopen", fake_urlopen):
        prs = github.fetch("someuser", token="t")
    assert len(prs) == 102
    assert calls[1]["variables"]["after"] == "cursor1"


def test_null_nodes_skipped():
    def fake_urlopen(req, timeout=None):
        return io.BytesIO(_page([None, _node(1)]))

    with mock.patch.object(github.urllib.request, "urlopen", fake_urlopen):
        prs = github.fetch("someuser", token="t")
    assert [p.number for p in prs] == [1]
