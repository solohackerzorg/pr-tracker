from datetime import datetime, timedelta, timezone
from pr_tracker.core import PullRequest, sort_prs, summary

def make(days=0, **kw):
    return PullRequest("a/b",1,"Fix","https://example.com",datetime.now(timezone.utc)-timedelta(days=days),**kw)

def test_statuses():
    assert make(8).status=="stale"
    assert make(3).status=="no-response"
    assert make(review_decision="CHANGES_REQUESTED").status=="changes-requested"
    assert make(checks="FAILURE").status=="checks-failing"
    assert make(review_decision="APPROVED").status=="ready"
    assert make(draft=True).status=="draft"

def test_sort_and_summary():
    prs=[make(8),make(review_decision="CHANGES_REQUESTED")]
    assert sort_prs(prs)[0].status=="changes-requested"
    assert summary(prs)=={"stale":1,"changes-requested":1}

def test_approved_with_pending_checks_is_not_ready():
    assert make(review_decision="APPROVED", checks="PENDING").status == "waiting"
    assert make(review_decision="APPROVED", checks="SUCCESS").status == "ready"
    assert make(review_decision="APPROVED").status == "ready"

def test_naive_datetime_does_not_crash():
    from datetime import datetime as _dt
    pr = PullRequest("a/b", 1, "Fix", "https://example.com", _dt.now())
    assert pr.age_days == 0
