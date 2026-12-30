from __future__ import annotations

import json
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


def _first_response(node, author):
    times = []
    for key, field in (("commentsList", "createdAt"), ("reviews", "submittedAt")):
        for item in ((node.get(key) or {}).get("nodes") or []):
            if not item:
                continue
            login = ((item.get("author") or {}).get("login") or "")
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
            data = json.load(r)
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
        raise RuntimeError(message or "GitHub API returned an error.")
    return data.get("data") or {}


def _repo_from_url(url):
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
    return {"merged": (data.get("merged") or {}).get("issueCount") or 0,
            "closed_unmerged": (data.get("closed") or {}).get("issueCount") or 0}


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
        search = data.get("search") or {}
        for n in search.get("nodes") or []:
            if not n or not n.get("url") or n["url"] in seen:
                continue
            updated = _parse_dt(n.get("updatedAt")) or _parse_dt(n.get("createdAt"))
            if updated is None:
                continue
            seen.add(n["url"])
            rollup = None
            nodes = ((n.get("commits") or {}).get("nodes")) or []
            if nodes and nodes[0]:
                commit = nodes[0].get("commit") or {}
                rollup = (commit.get("statusCheckRollup") or {}).get("state")
            repo = ((n.get("repository") or {}).get("nameWithOwner")
                    or _repo_from_url(n["url"]))
            prs.append(PullRequest(
                repo, n.get("number") or 0, n.get("title") or "",
                n["url"], updated,
                bool(n.get("isDraft")),
                (n.get("comments") or {}).get("totalCount") or 0,
                n.get("reviewDecision"), rollup,
                author=((n.get("author") or {}).get("login") or author),
                created_at=_parse_dt(n.get("createdAt")),
                first_response_at=_first_response(n, author),
                additions=n.get("additions") or 0,
                deletions=n.get("deletions") or 0,
                changed_files=n.get("changedFiles") or 0,
                mergeable=n.get("mergeable")))
        page = search.get("pageInfo") or {}
        if not page.get("hasNextPage") or not page.get("endCursor"):
            break
        after = page["endCursor"]
    return prs
