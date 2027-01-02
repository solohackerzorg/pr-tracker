from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from datetime import datetime

from .core import PullRequest

# GitHub usernames: alphanumeric or single hyphens, never starting or ending
# with a hyphen, at most 39 characters. Validating before building the search
# query stops query injection such as "victim is:merged".
_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")

# GitHub search returns at most 1,000 results; page through all of them
# instead of silently stopping at the first 100.
_MAX_PAGES = 10
_MAX_RESPONSE_BYTES = 16 * 1024 * 1024

QUERY = """
query($q:String!,$after:String){search(query:$q,type:ISSUE,first:100,after:$after){
 pageInfo{hasNextPage endCursor}
 nodes{... on PullRequest{
 number title url isDraft createdAt updatedAt additions deletions changedFiles
 mergeable author{login} comments{totalCount} reviewDecision
 repository{nameWithOwner}
 commentsList:comments(first:5){nodes{createdAt author{login}}}
 reviews(first:5){nodes{submittedAt author{login}}}
 commits(last:1){nodes{commit{statusCheckRollup{state}}}}
}}}}
"""

COUNT_QUERY = """
query($merged:String!,$closed:String!){
 merged:search(query:$merged,type:ISSUE,first:1){issueCount}
 closed:search(query:$closed,type:ISSUE,first:1){issueCount}
}
"""


def validate_username(author: str) -> str:
    author = (author or "").strip()
    if author.startswith("@"):
        author = author[1:]
    if not _USERNAME_RE.match(author):
        raise ValueError(
            f"invalid GitHub username: {author!r} "
            "(letters, numbers and single hyphens only)")
    return author


def _parse_dt(value):
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _as_list(value):
    return value if isinstance(value, list) else []


def _as_int(value, default=0):
    """Coerce an API numeric field; junk becomes the default, never a crash
    later in status or merge-probability comparisons."""
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        # json.loads accepts Infinity/NaN by default; int() on those
        # raises instead of coercing, so treat them as junk.
        return int(value) if math.isfinite(value) else default
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return default
    return default


def _as_count(value):
    """Non-negative count: negative API values are junk, not data, and
    would otherwise corrupt status, alerts and merge-rate maths."""
    return max(0, _as_int(value))


def _as_str(value, default=""):
    return value if isinstance(value, str) else default


def _as_opt_str(value):
    return value if isinstance(value, str) and value else None


def _first_response(node, author):
    times = []
    node = _as_dict(node)
    for key, field in (("commentsList", "createdAt"), ("reviews", "submittedAt")):
        for item in _as_list(_as_dict(node.get(key)).get("nodes")):
            if not isinstance(item, dict):
                continue
            login = _as_str(_as_dict(item.get("author")).get("login"))
            if login.lower() == author.lower() or login.endswith("[bot]"):
                continue
            when = _parse_dt(item.get(field))
            if when:
                times.append(when)
    return min(times) if times else None


def _graphql(token, query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"Bearer {token.strip()}",
                 "Content-Type": "application/json",
                 "User-Agent": "pr-tracker"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            # Cap the body so a broken or hostile endpoint cannot exhaust
            # memory with an endless response. Real search pages are far
            # below this.
            raw = r.read(_MAX_RESPONSE_BYTES + 1)
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise RuntimeError(
                "GitHub API returned an oversized response.")
        data = json.loads(raw)
    except urllib.error.HTTPError as exc:
        # Never include the token or request headers in error messages.
        if exc.code in (403, 429):
            retry = exc.headers.get("Retry-After") if exc.headers else None
            wait = f" Retry after {retry} seconds." if retry else ""
            raise RuntimeError(
                f"GitHub API rate limit hit (HTTP {exc.code}).{wait} "
                "Wait a bit and try again.") from None
        if exc.code == 401:
            raise RuntimeError(
                "GitHub rejected the token (HTTP 401). Check that "
                "GITHUB_TOKEN is set to a valid token.") from None
        raise RuntimeError(
            f"GitHub API request failed (HTTP {exc.code}).") from None
    except (ValueError, UnicodeDecodeError):
        raise RuntimeError(
            "GitHub API returned an unreadable response.") from None
    if not isinstance(data, dict):
        raise RuntimeError("GitHub API returned an unreadable response.")
    if data.get("errors"):
        first = data["errors"][0] if isinstance(data["errors"], list) else {}
        message = (first.get("message") if isinstance(first, dict) else None)
        raise RuntimeError(message if isinstance(message, str) and message
                           else "GitHub API returned an error.")
    return _as_dict(data.get("data"))


def _repo_from_url(url):
    if not isinstance(url, str):
        return "unknown/unknown"
    parts = url.split("github.com/", 1)[-1].split("/")
    return "/".join(parts[:2]) if len(parts) >= 2 else "unknown/unknown"


def fetch_counts(author: str, token: str | None = None):
    """Merged and closed-unmerged totals for contributor stats."""
    author = validate_username(author)
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("Set GITHUB_TOKEN.")
    data = _graphql(token, COUNT_QUERY, {
        "merged": f"is:pr is:merged author:{author}",
        "closed": f"is:pr is:closed is:unmerged author:{author}"})
    return {"merged": _as_count(_as_dict(data.get("merged")).get("issueCount")),
            "closed_unmerged": _as_count(
                _as_dict(data.get("closed")).get("issueCount"))}


def fetch(author: str, token: str | None = None):
    author = validate_username(author)
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError(
            "Set GITHUB_TOKEN. Create a fine-grained token with public "
            "repository read access.")
    prs: list[PullRequest] = []
    seen: set[str] = set()
    after = None
    for _ in range(_MAX_PAGES):
        data = _graphql(token, QUERY,
                        {"q": f"is:pr is:open author:{author}", "after": after})
        search = _as_dict(data.get("search"))
        for n in _as_list(search.get("nodes")):
            if not isinstance(n, dict):
                continue
            url = n.get("url")
            if not isinstance(url, str) or not url or url in seen:
                continue
            updated = _parse_dt(n.get("updatedAt")) or _parse_dt(n.get("createdAt"))
            if updated is None:
                continue
            seen.add(url)
            rollup = None
            nodes = _as_list(_as_dict(n.get("commits")).get("nodes"))
            if nodes and isinstance(nodes[0], dict):
                commit = _as_dict(nodes[0].get("commit"))
                rollup = _as_opt_str(
                    _as_dict(commit.get("statusCheckRollup")).get("state"))
            repo = (_as_str(_as_dict(n.get("repository")).get("nameWithOwner"))
                    or _repo_from_url(url))
            prs.append(PullRequest(
                repo, _as_count(n.get("number")), _as_str(n.get("title")),
                url, updated,
                bool(n.get("isDraft")),
                _as_count(_as_dict(n.get("comments")).get("totalCount")),
                _as_opt_str(n.get("reviewDecision")), rollup,
                author=(_as_str(_as_dict(n.get("author")).get("login"))
                        or author),
                created_at=_parse_dt(n.get("createdAt")),
                first_response_at=_first_response(n, author),
                additions=_as_count(n.get("additions")),
                deletions=_as_count(n.get("deletions")),
                changed_files=_as_count(n.get("changedFiles")),
                mergeable=_as_opt_str(n.get("mergeable"))))
        page = _as_dict(search.get("pageInfo"))
        if not page.get("hasNextPage") or not isinstance(page.get("endCursor"), str):
            break
        if page["endCursor"] == after:
            break  # cursor not advancing; do not refetch the same page
        after = page["endCursor"]
    return prs
