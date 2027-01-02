"""Cycle 18: bidi spoofing, CSV/markdown gaps, malformed numbers, --repo."""
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest

from pr_tracker import cli, github
from pr_tracker.core import (PullRequest, csv_report, filter_by_repo,
                             follow_up_draft, markdown_report,
                             sanitize_terminal)

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime.now(timezone.utc)


def make(days=0, repo="a/b", number=1, title="Fix", **kw):
    kw.setdefault("created_at", NOW - timedelta(days=max(days, 1)))
    return PullRequest(repo, number, title,
                       f"https://github.com/{repo}/pull/{number}",
                       NOW - timedelta(days=days), **kw)


def test_sanitize_strips_bidi_and_line_separators():
    dirty = "safe \u202eevil\u202c \u2066x\u2069 line\u2028sep\u2029bom\ufeffend"
    clean = sanitize_terminal(dirty)
    for ch in "\u202e\u202c\u2066\u2069\u2028\u2029\ufeff":
        assert ch not in clean
    assert "safe" in clean and "evil" in clean


def test_csv_guards_bom_and_pipe_formula_starts():
    out = csv_report([make(title="\ufeff=HYPERLINK(1)"),
                      make(number=2, title="|calc")])
    assert "'=HYPERLINK(1)" in out
    assert "'|calc" in out


def test_as_int_survives_infinity_and_nan():
    assert github._as_int(float("inf")) == 0
    assert github._as_int(float("nan")) == 0
    assert github._as_int(3.9) == 3


def test_negative_counts_clamped_in_fetch():
    node = {"number": -1, "title": "x", "url": "https://github.com/a/b/pull/1",
            "isDraft": False, "updatedAt": "2027-01-01T00:00:00Z",
            "comments": {"totalCount": -5}, "additions": -10,
            "deletions": -2, "changedFiles": -1,
            "repository": {"nameWithOwner": "a/b"}, "commits": {"nodes": []}}
    body = json.dumps({"data": {"search": {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [node]}}}).encode()
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(body)):
        prs = github.fetch("alice", token="x")
    assert prs[0].comments == 0
    assert prs[0].additions == 0 and prs[0].number == 0


def test_non_finite_json_numbers_do_not_crash_fetch():
    body = (b'{"data":{"search":{"pageInfo":{"hasNextPage":false,'
            b'"endCursor":null},"nodes":[{"number":1,"title":"x",'
            b'"url":"https://github.com/a/b/pull/1","isDraft":false,'
            b'"updatedAt":"2027-01-01T00:00:00Z","additions":Infinity,'
            b'"comments":{"totalCount":NaN},'
            b'"repository":{"nameWithOwner":"a/b"},'
            b'"commits":{"nodes":[]}}]}}}')
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(body)):
        try:
            prs = github.fetch("alice", token="x")
            assert prs[0].additions == 0 and prs[0].comments == 0
        except RuntimeError:
            pass  # rejecting the payload cleanly is also acceptable


def test_oversized_response_rejected_cleanly():
    body = b'{"data": {}}' + b" " * (17 * 1024 * 1024)
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(body)):
        with pytest.raises(RuntimeError):
            github.fetch("alice", token="x")


def test_repeated_cursor_stops_pagination():
    page = json.dumps({"data": {"search": {
        "pageInfo": {"hasNextPage": True, "endCursor": "same"},
        "nodes": []}}}).encode()
    calls = []
    def fake(req, timeout=None):
        calls.append(1)
        return io.BytesIO(page)
    with mock.patch.object(github.urllib.request, "urlopen", fake):
        github.fetch("alice", token="x")
    assert len(calls) == 2  # first page + one repeat, then stop


def test_markdown_draft_cannot_inject_heading_or_mention():
    pr = make(9, title="x\n# Injected heading\nping @maintainer")
    md = markdown_report(["alice"], [pr], [pr], follow_ups=True)
    assert "\n# Injected" not in md
    assert "@maintainer" not in md.replace("\\@", "")


def test_follow_up_draft_neutralises_mentions_and_controls():
    draft = follow_up_draft(make(9, title="ping @maintainer \x1b[31mred"))
    assert "@maintainer" not in draft.replace("@\u200b", "")
    assert "\x1b" not in draft


def test_next_follow_up_never_in_the_past():
    pr = make(60, review_decision="APPROVED")
    assert pr.next_follow_up >= NOW.date().isoformat()


def test_filter_by_repo_full_and_bare_names():
    prs = [make(repo="a/b"), make(repo="c/d", number=2),
           make(repo="x/b", number=3)]
    assert [p.number for p in filter_by_repo(prs, ["A/B"])] == [1]
    assert [p.number for p in filter_by_repo(prs, ["b"])] == [1, 3]
    assert filter_by_repo(prs, []) == prs


def test_cli_repo_filter_repeatable_and_validated(capsys):
    prs = [make(repo="a/b"), make(repo="c/d", number=2)]
    with mock.patch.object(cli, "fetch", return_value=prs):
        rc = cli.main(["alice", "--repo", "a/b", "--repo", "nope", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert [p["repo"] for p in payload["pull_requests"]] == ["a/b"]
    with mock.patch.object(cli, "fetch", return_value=prs):
        assert cli.main(["alice", "--repo", "bad repo!"]) == 2


def test_cli_csv_follow_ups_warns_instead_of_silent_ignore(capsys):
    with mock.patch.object(cli, "fetch", return_value=[make()]):
        assert cli.main(["alice", "--csv", "--follow-ups"]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("author,repo,number")
    assert "follow-ups" in captured.err


def test_demo_number_comments_and_merged_total_hardening():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    # Malformed API values must be coerced/escaped, never raw innerHTML.
    assert "num(it.number)" in html
    assert "num(it.comments)" in html
    assert "Number.isFinite" in html
    assert "#${p.number}" not in html  # rendered as esc(p.number)
    assert "${p.comments}" not in html.replace("esc(p.comments)", "")
    # Unknown merged total must not render as the literal text null.
    assert 'mergedTotal??"n/a"' in html
    assert "1.3.0" in html


def test_version_is_1_3_0():
    import pr_tracker
    assert pr_tracker.__version__ == "1.3.0"
    assert 'version = "1.3.0"' in (ROOT / "pyproject.toml").read_text()
    assert "## 1.3.0" in (ROOT / "CHANGELOG.md").read_text()
    assert "--repo" in (ROOT / "README.md").read_text()
