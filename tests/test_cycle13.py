"""Cycle 13: terminal/markdown/CSV injection, conflicting PRs, malformed API data."""
import csv
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest

from pr_tracker import cli, github
from pr_tracker.core import (PullRequest, csv_report, follow_up_draft,
                             markdown_report, review_queue, sanitize_terminal)

NOW = datetime.now(timezone.utc)
ROOT = Path(__file__).resolve().parents[1]


def make(days=0, **kw):
    kw.setdefault("author", "alice")
    repo = kw.pop("repo", "a/b")
    title = kw.pop("title", "Fix")
    url = kw.pop("url", "https://github.com/a/b/pull/1")
    return PullRequest(repo, 1, title, url,
                       NOW - timedelta(days=days), **kw)


def test_sanitize_terminal_strips_escape_sequences():
    dirty = "Fix\x1b[31mRED\x1b]8;;https://evil.example\x07link\x1b]8;;\x07\x00\x9b31m"
    clean = sanitize_terminal(dirty)
    assert "\x1b" not in clean and "\x07" not in clean and "\x00" not in clean
    assert "\x9b" not in clean
    assert "Fix" in clean and "RED" in clean


def test_cli_terminal_output_has_no_escape_injection(capsys):
    pr = make(title="Fix\x1b[2J\x1b[Hspoofed", repo="a/b\x1b[31m",
              url="https://github.com/a/b/pull/1\x1b[31m")
    with mock.patch.object(cli, "fetch", return_value=[pr]):
        assert cli.main(["alice"]) == 0
    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert "spoofed" in out


def test_cli_error_message_has_no_escape_injection(capsys):
    with mock.patch.object(cli, "fetch",
                           side_effect=RuntimeError("bad\x1b[31merror")):
        assert cli.main(["alice"]) == 2
    assert "\x1b" not in capsys.readouterr().err


def test_approved_conflicting_pr_is_not_ready():
    pr = make(review_decision="APPROVED", checks="SUCCESS",
              mergeable="CONFLICTING")
    assert pr.status == "conflicting"
    assert pr not in review_queue([pr])
    assert pr.next_follow_up is None
    draft = follow_up_draft(pr)
    assert "ready to merge" not in draft
    assert "conflict" in draft.lower() and "rebase" in draft.lower()


def test_conflicting_priority_and_alert():
    from pr_tracker.core import sort_prs
    prs = [make(review_decision="APPROVED"), make(mergeable="CONFLICTING")]
    # PullRequest is positional-friendly; number override via attribute
    prs[1].number = 2
    assert sort_prs(prs)[0].status == "conflicting"
    assert make(4, mergeable="CONFLICTING").stale_alert == "critical"
    assert make(1, mergeable="CONFLICTING").stale_alert == "watch"


def test_cli_status_filter_accepts_conflicting(capsys):
    pr = make(review_decision="APPROVED", mergeable="CONFLICTING")
    with mock.patch.object(cli, "fetch", return_value=[pr]):
        assert cli.main(["alice", "--status", "conflicting", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [p["status"] for p in payload["pull_requests"]] == ["conflicting"]


def test_markdown_escapes_backslash_pipe_and_html():
    pr = make(title=r"a\|b <script>alert(1)</script> & more")
    md = markdown_report(["alice"], [pr], [pr])
    assert "<script>" not in md
    assert "&lt;script&gt;" in md
    # Backslash escaped first, then pipe: no bare cell-breaking sequence.
    assert r"a\\\|b" in md


def test_markdown_link_destination_cannot_be_hijacked():
    pr = make(url="https://github.com/a/b/pull/1) [click](javascript:alert(1))")
    md = markdown_report(["alice"], [pr], [pr])
    assert "](javascript:" not in md
    assert "pull/1) " not in md


def test_markdown_javascript_url_is_not_linked():
    pr = make(url="javascript:alert(1)")
    md = markdown_report(["alice"], [pr], [pr])
    assert "(javascript:" not in md
    assert "a/b#1" in md


def test_markdown_follow_up_draft_escapes_title_html():
    pr = make(title="<img src=x onerror=alert(1)>")
    md = markdown_report(["alice"], [pr], [pr], follow_ups=True)
    assert "<img" not in md
    assert "&lt;img" in md


def _page(nodes):
    return json.dumps({"data": {"search": {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": nodes}}}).encode()


def test_malformed_node_types_do_not_crash_fetch():
    nodes = [
        "not-a-dict",
        42,
        {"number": "7", "title": 123, "url": "https://github.com/a/b/pull/7",
         "isDraft": False, "updatedAt": "2026-12-29T00:00:00Z",
         "comments": {"totalCount": "5"}, "reviewDecision": 9,
         "repository": "a/b", "author": "alice",
         "additions": "10", "deletions": None, "changedFiles": "x",
         "mergeable": 3,
         "commentsList": {"nodes": ["junk", {"createdAt": "2026-12-28T00:00:00Z",
                                             "author": "bob"}]},
         "reviews": "junk",
         "commits": {"nodes": ["junk"]}},
        {"number": 8, "title": "ok", "url": 123,
         "updatedAt": "2026-12-29T00:00:00Z"},
    ]
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(_page(nodes))):
        prs = github.fetch("alice", token="x")
    assert len(prs) == 1
    pr = prs[0]
    assert pr.number == 7 and pr.comments == 5 and pr.additions == 10
    assert pr.changed_files == 0 and pr.title == ""
    assert pr.review_decision is None and pr.mergeable is None
    assert pr.status in {"waiting", "stale", "no-response"}


def test_fetch_counts_coerces_non_int():
    body = json.dumps({"data": {"merged": {"issueCount": "12"},
                                 "closed": {"issueCount": "junk"}}}).encode()
    with mock.patch.object(github.urllib.request, "urlopen",
                           return_value=io.BytesIO(body)):
        counts = github.fetch_counts("alice", token="x")
    assert counts == {"merged": 12, "closed_unmerged": 0}


def test_csv_export_columns_and_formula_injection_guard():
    pr = make(title="=HYPERLINK(\"https://evil.example\",\"click\")",
              review_decision="APPROVED", checks="SUCCESS", comments=3)
    pr2 = make(title="+2+2", repo="@evil/repo", author="-alice")
    pr2.number = 2
    rows = list(csv.DictReader(io.StringIO(csv_report([pr, pr2]))))
    assert rows[0]["title"].startswith("'=")
    assert rows[1]["title"] == "'+2+2"
    assert rows[1]["repo"] == "'@evil/repo"
    assert rows[1]["author"] == "'-alice"
    assert rows[0]["status"] == "ready"
    assert rows[0]["merge_probability_score"].isdigit()
    assert rows[0]["url"] == "https://github.com/a/b/pull/1"
    for col in ("author", "repo", "number", "age_days", "open_days",
                "comments", "draft", "review_decision", "checks",
                "stale_alert", "next_follow_up", "merge_probability_label"):
        assert col in rows[0]


def test_csv_quoting_and_control_stripping():
    pr = make(title='Fix, "quoted"\x1b[31m title')
    rows = list(csv.DictReader(io.StringIO(csv_report([pr]))))
    assert rows[0]["title"] == 'Fix, "quoted" title'


def test_cli_csv_flag_respects_filters_and_is_exclusive(capsys):
    prs = [make(title="=1+1"), make(9)]
    prs[1].number = 2
    with mock.patch.object(cli, "fetch", return_value=prs):
        assert cli.main(["alice", "--csv", "--status", "stale"]) == 0
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(rows) == 1 and rows[0]["status"] == "stale"
    with pytest.raises(SystemExit):
        cli.main(["alice", "--csv", "--json"])


def test_cli_stats_not_fetched_for_markdown_or_csv(capsys):
    pr = make()
    for flag in ("--markdown", "--csv"):
        with mock.patch.object(cli, "fetch", return_value=[pr]), \
                mock.patch.object(cli, "fetch_counts") as counts:
            assert cli.main(["alice", flag, "--stats"]) == 0
        counts.assert_not_called()
        capsys.readouterr()


def test_cli_broken_pipe_is_quiet():
    pr = make()
    with mock.patch.object(cli, "fetch", return_value=[pr]), \
            mock.patch("builtins.print", side_effect=BrokenPipeError):
        assert cli.main(["alice"]) == 0


def test_demo_sanitises_hrefs_and_bot_approvals():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "safeUrl" in html
    assert 'href="${esc(safeUrl(p.url))}"' in html
    assert "endsWith(\"[bot]\")" in html
    # Bot/author reviews must not set the approval state.
    assert "isBotOrAuthor" in html
    assert "1.3.0" in html
    assert "--csv" in html


def test_version_is_current():
    import pr_tracker
    assert pr_tracker.__version__ == "1.3.0"
    assert 'version = "1.3.0"' in (ROOT / "pyproject.toml").read_text()
