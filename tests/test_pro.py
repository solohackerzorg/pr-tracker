"""PR Tracker Pro: probability, response estimates, alerts, queue, team."""
from datetime import datetime, timedelta, timezone

from pr_tracker.core import (PullRequest, contributor_stats, follow_up_draft,
                             merge_probability, pr_to_dict,
                             response_estimate_for, response_estimates,
                             review_queue, team_stats)

NOW = datetime.now(timezone.utc)


def make(days=0, repo="a/b", number=1, **kw):
    kw.setdefault("created_at", NOW - timedelta(days=max(days, 1)))
    return PullRequest(repo, number, "Fix", f"https://example.com/{number}",
                       NOW - timedelta(days=days), **kw)


def test_merge_probability_approved_beats_changes_requested():
    good = merge_probability(make(review_decision="APPROVED", checks="SUCCESS",
                                  comments=3, additions=20))
    bad = merge_probability(make(review_decision="CHANGES_REQUESTED",
                                 checks="FAILURE"))
    assert good["score"] > bad["score"]
    assert good["label"] == "high"
    assert "not a prediction" in good["note"]
    assert good["factors"]


def test_merge_probability_draft_and_stale_low():
    pr = make(30, draft=True)
    assert merge_probability(pr)["score"] < 45
    assert 2 <= merge_probability(make(90))["score"] <= 97


def test_stale_alert_levels():
    assert make(1).stale_alert == "none"
    assert make(4).stale_alert == "watch"
    assert make(8).stale_alert == "stale"
    assert make(25).stale_alert == "critical"
    assert make(25, draft=True).stale_alert == "none"
    assert make(4, review_decision="CHANGES_REQUESTED").stale_alert == "critical"


def test_response_estimates_median_and_unknown():
    responded = make(2, created_at=NOW - timedelta(days=2),
                     first_response_at=NOW - timedelta(days=1))
    estimates = response_estimates([responded])
    assert estimates["overall_median_hours"] == 24.0
    assert response_estimate_for(make(repo="x/y"), estimates)["sample"] == 1
    empty = response_estimates([make()])
    assert empty["overall_median_hours"] is None
    assert response_estimate_for(make(), empty)["median_hours"] is None


def test_review_queue_excludes_author_action_and_drafts():
    prs = [make(9, number=1), make(number=2, review_decision="CHANGES_REQUESTED"),
           make(number=3, draft=True), make(4, number=4)]
    assert [p.number for p in review_queue(prs)] == [1, 4]


def test_contributor_and_team_stats():
    stats = contributor_stats([make(9), make()], merged=8, closed_unmerged=2)
    assert stats["open"] == 2 and stats["merge_rate_percent"] == 80.0
    team = team_stats({"alice": [make(author="alice")],
                       "bob": [make(9, repo="c/d", author="bob")]})
    assert team["team"]["open"] == 2
    assert set(team["members"]) == {"alice", "bob"}


def test_follow_up_draft_varies_by_status_and_never_posts():
    ready = follow_up_draft(make(review_decision="APPROVED"))
    stale = follow_up_draft(make(10))
    assert "approval" in ready
    assert "quiet for 10 days" in stale
    assert "—" not in ready + stale


def test_pr_to_dict_pro_fields():
    data = pr_to_dict(make(9), response_estimates([]))
    for key in ("merge_probability", "stale_alert", "next_follow_up",
                "follow_up_draft", "maintainer_response_estimate"):
        assert key in data
