from __future__ import annotations

import csv
import html
import io
import re
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlparse

# C0/C1 control characters (including ESC) in PR titles, repo names or API
# error messages could inject ANSI/OSC terminal escape sequences and spoof
# or recolour the user's terminal. Strip them from anything printed.
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# Bidi overrides/isolates and direction marks can visually reorder printed
# text (spoofing which repo or title a line belongs to), U+2028/U+2029 act
# as line breaks in some terminals, and a stray BOM can hide a leading
# formula character from the CSV guard. Strip all of them too.
_BIDI_RE = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
# Whole escape sequences first (OSC hyperlinks/titles, CSI colours/cursor),
# so no readable "[31m" debris is left behind either.
_ESCAPE_RE = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)"
    r"|\x1b\[[0-?]*[ -/]*[@-~]"
    r"|\x9b[0-?]*[ -/]*[@-~]"
    r"|\x1b[@-Z\\-_]")


def sanitize_terminal(text) -> str:
    """Remove terminal control/escape sequences from external text."""
    text = str(text).replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = text.replace("\u2028", " ").replace("\u2029", " ")
    return _BIDI_RE.sub("", _CONTROL_RE.sub("", _ESCAPE_RE.sub("", text)))


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


@dataclass
class PullRequest:
    repo: str
    number: int
    title: str
    url: str
    updated_at: datetime
    draft: bool = False
    comments: int = 0
    review_decision: str | None = None
    checks: str | None = None
    author: str = ""
    created_at: datetime | None = None
    first_response_at: datetime | None = None
    additions: int = 0
    deletions: int = 0
    changed_files: int = 0
    mergeable: str | None = None

    @property
    def age_days(self) -> int:
        """Days since last update (kept for backward compatibility)."""
        return max(0, (datetime.now(timezone.utc) - _aware(self.updated_at)).days)

    @property
    def open_days(self) -> int:
        start = self.created_at or self.updated_at
        return max(0, (datetime.now(timezone.utc) - _aware(start)).days)

    @property
    def first_response_hours(self) -> float | None:
        if not self.created_at or not self.first_response_at:
            return None
        hours = (_aware(self.first_response_at) - _aware(self.created_at)).total_seconds() / 3600
        return max(0.0, hours)

    @property
    def status(self) -> str:
        if self.draft:
            return "draft"
        if self.review_decision == "CHANGES_REQUESTED":
            return "changes-requested"
        if self.checks in {"FAILURE", "ERROR"}:
            return "checks-failing"
        if self.mergeable == "CONFLICTING":
            return "conflicting"
        if self.review_decision == "APPROVED" and self.checks not in {"PENDING", "EXPECTED"}:
            return "ready"
        if self.age_days >= 7:
            return "stale"
        if self.comments == 0 and self.age_days >= 3:
            return "no-response"
        return "waiting"

    @property
    def stale_alert(self) -> str:
        """none | watch | stale | critical. Drafts never alert."""
        if self.draft:
            return "none"
        if self.status in {"changes-requested", "checks-failing", "conflicting"}:
            return "critical" if self.age_days >= 3 else "watch"
        if self.age_days >= 21:
            return "critical"
        if self.age_days >= 7:
            return "stale"
        if self.age_days >= 3 and self.comments == 0:
            return "watch"
        return "none"

    @property
    def next_follow_up(self) -> str | None:
        """Suggested follow-up date (ISO). None when action is on the author."""
        if self.status in {"changes-requested", "checks-failing", "conflicting", "draft"}:
            return None
        wait = 3 if self.status == "ready" else 7
        due = _aware(self.updated_at) + timedelta(days=wait)
        # An overdue follow-up is due today, not on a date in the past.
        return max(due.date(), datetime.now(timezone.utc).date()).isoformat()


def priority(pr: PullRequest) -> int:
    order = {"changes-requested": 0, "checks-failing": 1, "conflicting": 2,
             "ready": 3, "stale": 4, "no-response": 5, "waiting": 6,
             "draft": 7}
    return order[pr.status]


def sort_prs(prs):
    return sorted(prs, key=lambda p: (priority(p), -p.age_days))


def filter_by_repo(prs, repos):
    """Keep PRs in the given repositories (the --repo filter).

    Each entry is either a full ``owner/repo`` name or a bare repository
    name matching any owner. Matching is case-insensitive. An empty
    filter keeps everything.
    """
    wanted = {str(r).strip().lower() for r in repos if str(r).strip()}
    if not wanted:
        return list(prs)
    return [pr for pr in prs
            if pr.repo.lower() in wanted
            or pr.repo.rsplit("/", 1)[-1].lower() in wanted]


def summary(prs):
    counts: dict[str, int] = {}
    for pr in prs:
        counts[pr.status] = counts.get(pr.status, 0) + 1
    return counts


def merge_probability(pr: PullRequest) -> dict:
    """Honest heuristic, not a prediction.

    Returns a 0-100 score with the factors that moved it, so the number is
    never presented as a guarantee. Based only on visible signals: review
    decision, checks, draft state, quiet time, engagement and diff size.
    """
    score = 50
    factors: list[str] = []
    if pr.draft:
        score -= 35
        factors.append("draft, not ready for review (-35)")
    if pr.review_decision == "APPROVED":
        score += 30
        factors.append("approved in review (+30)")
    elif pr.review_decision == "CHANGES_REQUESTED":
        score -= 30
        factors.append("changes requested (-30)")
    elif pr.review_decision == "REVIEW_REQUIRED":
        score -= 5
        factors.append("review still required (-5)")
    if pr.checks == "SUCCESS":
        score += 12
        factors.append("checks passing (+12)")
    elif pr.checks in {"FAILURE", "ERROR"}:
        score -= 25
        factors.append("checks failing (-25)")
    elif pr.checks in {"PENDING", "EXPECTED"}:
        score -= 5
        factors.append("checks still running (-5)")
    if pr.mergeable == "CONFLICTING":
        score -= 20
        factors.append("merge conflicts (-20)")
    if pr.age_days >= 21:
        score -= 18
        factors.append("quiet for 21+ days (-18)")
    elif pr.age_days >= 7:
        score -= 10
        factors.append("quiet for 7+ days (-10)")
    elif pr.age_days >= 3 and pr.comments == 0:
        score -= 6
        factors.append("no response after 3+ days (-6)")
    if pr.comments >= 5:
        score += 6
        factors.append("active discussion (+6)")
    elif pr.comments >= 1:
        score += 3
        factors.append("some discussion (+3)")
    size = pr.additions + pr.deletions
    if size > 1000:
        score -= 10
        factors.append("very large diff, slower to review (-10)")
    elif 0 < size <= 100:
        score += 5
        factors.append("small diff, easy to review (+5)")
    score = max(2, min(97, score))
    label = "high" if score >= 75 else "medium" if score >= 45 else "low"
    return {"score": score, "label": label, "factors": factors,
            "note": "heuristic estimate from visible signals, not a prediction"}


def response_estimates(prs) -> dict:
    """Median first-response time per repo, from PRs that have response data.

    Honest about sample size: a repo estimate needs at least one responded
    PR in the sample, otherwise it falls back to the overall median, and if
    there is no response data at all the estimate is None (unknown).
    """
    by_repo: dict[str, list[float]] = {}
    overall: list[float] = []
    for pr in prs:
        hours = pr.first_response_hours
        if hours is None:
            continue
        by_repo.setdefault(pr.repo, []).append(hours)
        overall.append(hours)
    repos = {repo: {"median_hours": round(statistics.median(values), 1),
                    "sample": len(values)}
             for repo, values in by_repo.items()}
    return {"repos": repos,
            "overall_median_hours": round(statistics.median(overall), 1) if overall else None,
            "sample": len(overall)}


def response_estimate_for(pr: PullRequest, estimates: dict) -> dict:
    repo = estimates.get("repos", {}).get(pr.repo)
    if repo:
        return {"median_hours": repo["median_hours"], "sample": repo["sample"],
                "basis": f"{repo['sample']} responded PR(s) in {pr.repo}"}
    if estimates.get("overall_median_hours") is not None:
        return {"median_hours": estimates["overall_median_hours"],
                "sample": estimates["sample"],
                "basis": f"{estimates['sample']} responded PR(s) across repos"}
    return {"median_hours": None, "sample": 0,
            "basis": "no first-response data in this sample yet"}


def review_queue(prs):
    """PRs waiting on reviewers or a maintainer, oldest quiet first."""
    queued = [p for p in prs if p.status in {"waiting", "no-response", "stale", "ready"}]
    return sorted(queued, key=lambda p: -p.age_days)


def contributor_stats(prs, merged: int | None = None,
                      closed_unmerged: int | None = None) -> dict:
    repos = sorted({p.repo for p in prs})
    stats = {
        "open": len(prs),
        "repos": len(repos),
        "repo_list": repos,
        "by_status": summary(prs),
        "stale_alerts": sum(1 for p in prs if p.stale_alert in {"stale", "critical"}),
        "in_review_queue": len(review_queue(prs)),
        "avg_quiet_days": round(statistics.mean([p.age_days for p in prs]), 1) if prs else 0,
        "avg_merge_probability": (
            round(statistics.mean([merge_probability(p)["score"] for p in prs]), 1)
            if prs else None),
    }
    if merged is not None:
        stats["merged"] = merged
    if merged is not None and closed_unmerged is not None:
        decided = merged + closed_unmerged
        stats["closed_unmerged"] = closed_unmerged
        stats["merge_rate_percent"] = round(100 * merged / decided, 1) if decided else None
    estimates = response_estimates(prs)
    stats["median_first_response_hours"] = estimates["overall_median_hours"]
    stats["response_sample"] = estimates["sample"]
    return stats


def team_stats(by_author: dict) -> dict:
    """by_author: {username: [PullRequest, ...]}"""
    members = {user: contributor_stats(prs) for user, prs in by_author.items()}
    all_prs = [p for prs in by_author.values() for p in prs]
    return {"members": members, "team": contributor_stats(all_prs),
            "review_queue": review_queue(all_prs)}


def follow_up_draft(pr: PullRequest) -> str:
    """Polite follow-up comment draft. Never posted automatically."""
    ref = f"{pr.repo}#{pr.number}"
    if pr.status == "ready":
        body = ("Hi, thanks for the approval on this one. It looks ready to merge "
                "whenever you have a moment. Happy to rebase if anything has moved "
                "since the review.")
    elif pr.status == "conflicting":
        body = ("Hi, this PR currently has merge conflicts with the base "
                "branch, so I will rebase it and push an update. Flagging "
                "here in case the conflicting changes need a second look.")
    elif pr.status == "changes-requested":
        body = ("Hi, I have pushed updates addressing the requested changes. "
                "Could you take another look when you get a chance? "
                "Happy to adjust further if needed.")
    elif pr.status == "checks-failing":
        body = ("Hi, I am looking into the failing checks on this PR and will push "
                "a fix. Flagging here in case any failure looks unrelated to this change.")
    elif pr.status == "no-response":
        body = (f"Hi, gentle ping on this PR, open for {pr.open_days} days with no "
                "feedback yet. A quick look, or a pointer to the right reviewer, "
                "would mean a lot. Happy to change the approach if it does not fit.")
    elif pr.status == "stale":
        body = (f"Hi, following up on this PR, quiet for {pr.age_days} days. "
                "It is still ready from my side and I can rebase on request. "
                "Please let me know if it should be closed instead.")
    else:
        body = ("Hi, checking in on this PR. Please let me know if you need "
                "anything else from my side to move it forward.")
    # The draft is meant to be pasted into a GitHub comment, so a title
    # containing @someone must not ping them: a zero-width space after
    # each @ keeps the text readable without creating a mention.
    # Control/escape characters are stripped for the same reason.
    title = sanitize_terminal(pr.title).replace("@", "@\u200b")
    return (f"[{sanitize_terminal(ref)}] {title}\n{body}\n"
            f"{sanitize_terminal(pr.url)}")


def pr_to_dict(pr: PullRequest, estimates: dict | None = None) -> dict:
    data = {
        "repo": pr.repo, "number": pr.number, "title": pr.title, "url": pr.url,
        "author": pr.author, "status": pr.status, "age_days": pr.age_days,
        "open_days": pr.open_days, "comments": pr.comments, "draft": pr.draft,
        "review_decision": pr.review_decision, "checks": pr.checks,
        "stale_alert": pr.stale_alert, "next_follow_up": pr.next_follow_up,
        "merge_probability": merge_probability(pr),
        "first_response_hours": (round(pr.first_response_hours, 1)
                                 if pr.first_response_hours is not None else None),
        "follow_up_draft": follow_up_draft(pr),
    }
    if estimates is not None:
        data["maintainer_response_estimate"] = response_estimate_for(pr, estimates)
    return data


def _md_cell(text) -> str:
    # Escape backslash first so a title like a\|b cannot smuggle a bare
    # pipe that breaks the table cell, then HTML-escape so <...> in a
    # title cannot inject markup into rendered Markdown.
    clean = sanitize_terminal(text).replace("\\", "\\\\").replace("|", "\\|")
    # A report pasted into GitHub must not ping people named in a title.
    clean = clean.replace("@", "\\@")
    return html.escape(clean, quote=False)


def _md_link_text(text) -> str:
    clean = sanitize_terminal(text).replace("\\", "\\\\")
    clean = clean.replace("[", "\\[").replace("]", "\\]").replace("|", "\\|")
    clean = clean.replace("@", "\\@")
    return html.escape(clean, quote=False)


def _md_link_destination(url) -> str | None:
    """Safe Markdown link destination, or None to render plain text.

    Only http(s) URLs are linked (a javascript: URL from a malformed API
    payload must never become clickable), and characters that could end
    the destination early or hijack the link are percent-encoded.
    """
    url = sanitize_terminal(url).strip()
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return quote(url, safe=":/?#[]@!$&\'*+,;=~%-._")


def _md_draft(text) -> str:
    """Escape a follow-up draft for embedding in a Markdown report."""
    lines = []
    for line in str(text).splitlines():
        clean = sanitize_terminal(line).replace("\\", "\\\\")
        # Escape Markdown structure characters so a multi-line title
        # cannot inject a heading, quote, list, emphasis or a mention
        # into the report that embeds this draft.
        for ch in "[]`#>*_~@":
            clean = clean.replace(ch, "\\" + ch)
        clean = re.sub(r"^(\s*)[-+](?=\s)", r"\1\\-", clean)
        clean = re.sub(r"^(\s*\d+)([.)])(?=\s)", r"\1\\\2", clean)
        lines.append(html.escape(clean, quote=False))
    return "\n".join(lines)


def markdown_report(authors, all_prs, shown, follow_ups: bool = False) -> str:
    """Markdown report for weekly updates, wikis and chat posts.

    `all_prs` drives the summary counts; `shown` is the (possibly filtered)
    list rendered in the table. Titles are escaped so a pipe, backslash,
    newline or HTML in a PR title cannot break the table or inject markup,
    and only http(s) URLs become links.
    """
    counts = summary(all_prs)
    lines = [
        "# PR Tracker report",
        "",
        f"Open pull requests for {', '.join(_md_cell(a) for a in authors)}: "
        f"**{len(all_prs)}**"
        + (f" (showing {len(shown)})" if len(shown) != len(all_prs) else ""),
        "",
        "Summary: " + (", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
                       or "none"),
        "",
        "| Status | Pull request | Title | Quiet | Merge probability | Alert |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for pr in shown:
        prob = merge_probability(pr)
        label = _md_link_text(f"{pr.repo}#{pr.number}")
        destination = _md_link_destination(pr.url)
        ref = f"[{label}]({destination})" if destination else label
        lines.append(
            f"| {pr.status} | {ref} "
            f"| {_md_cell(pr.title)} | {pr.age_days}d "
            f"| {prob['score']}% ({prob['label']}) | {pr.stale_alert} |")
    if not shown:
        lines.append("| - | - | No pull requests match. | - | - | - |")
    lines += ["",
              "_Merge probability is a heuristic from visible signals, "
              "not a prediction. Generated by "
              "[PR Tracker](https://github.com/solohackerzorg/pr-tracker)._"]
    if follow_ups and shown:
        lines += ["", "## Follow-up drafts", ""]
        for pr in shown:
            lines += [f"### {_md_link_text(pr.repo)}#{pr.number}", "",
                      _md_draft(follow_up_draft(pr)), ""]
    return "\n".join(lines) + "\n"


CSV_COLUMNS = ["author", "repo", "number", "title", "status", "age_days",
               "open_days", "comments", "draft", "review_decision",
               "checks", "stale_alert", "next_follow_up",
               "merge_probability_score", "merge_probability_label", "url"]


def _csv_cell(value):
    """Neutralise spreadsheet formula injection in external text.

    A PR title like =HYPERLINK(...) or +2+2 must open as text, not as a
    formula, so cells starting with =, +, -, @, tab or CR (after optional
    leading spaces) get a leading single quote. Terminal control
    characters are stripped too.
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return value
    text = sanitize_terminal(value)
    # "|" starts a DDE command in some spreadsheet apps, so it is
    # guarded alongside the classic =, +, - and @ formula starts.
    if text.lstrip(" \t\r\ufeff")[:1] in {"=", "+", "-", "@", "|"}:
        return "'" + text
    return text


def csv_report(shown) -> str:
    """CSV export for spreadsheets and weekly tracking.

    Respects whatever filtering produced `shown`. Proper csv-module
    quoting plus a formula-injection guard on every text cell.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for pr in shown:
        prob = merge_probability(pr)
        writer.writerow([_csv_cell(v) for v in (
            pr.author, pr.repo, pr.number, pr.title, pr.status,
            pr.age_days, pr.open_days, pr.comments, pr.draft,
            pr.review_decision, pr.checks, pr.stale_alert,
            pr.next_follow_up, prob["score"], prob["label"], pr.url)])
    return buffer.getvalue()
