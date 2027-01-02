from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error

from . import __version__
from .core import (contributor_stats, csv_report, filter_by_repo,
                   follow_up_draft,
                   markdown_report, merge_probability, pr_to_dict,
                   response_estimate_for, response_estimates, review_queue,
                   sanitize_terminal, sort_prs, summary, team_stats)
from .github import fetch, fetch_counts, validate_username

STATUSES = ["changes-requested", "checks-failing", "conflicting", "ready",
            "stale", "no-response", "waiting", "draft"]


def _fmt_hours(hours):
    if hours is None:
        return "unknown yet"
    if hours < 24:
        return f"about {hours:.0f}h"
    return f"about {hours / 24:.1f}d"


def _run(argv=None):
    p = argparse.ArgumentParser(
        prog="pr-tracker",
        description="PR Tracker Pro: stale, blocked and ready GitHub pull "
                    "requests, with merge probability, maintainer response "
                    "estimates, stale alerts, a review queue, contributor "
                    "stats, follow-up drafts and team view.")
    p.add_argument("authors", nargs="+",
                   help="GitHub username(s). Pass several for team view.")
    p.add_argument("--version", action="version",
                   version=f"pr-tracker {__version__}")
    fmt = p.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="Output JSON")
    fmt.add_argument("--markdown", action="store_true",
                     help="Output a Markdown report for weekly updates")
    fmt.add_argument("--csv", action="store_true",
                     help="Output CSV for spreadsheets and weekly tracking")
    p.add_argument("--status", choices=STATUSES,
                   help="Only show one status, for example stale")
    p.add_argument("--repo", action="append", default=[], metavar="OWNER/REPO",
                   help="Only show PRs in this repository (repeatable; "
                        "a bare repo name matches any owner)")
    p.add_argument("--queue", action="store_true",
                   help="Show only the review queue (waiting on reviewers)")
    p.add_argument("--alerts", action="store_true",
                   help="Show only stale or critical alerts")
    p.add_argument("--follow-ups", action="store_true",
                   help="Print a polite follow-up draft for each shown PR")
    p.add_argument("--stats", action="store_true",
                   help="Include merged/closed contributor stats (extra API call)")
    args = p.parse_args(argv)
    try:
        for repo in args.repo:
            if not re.fullmatch(r"[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)?",
                                repo.strip()):
                raise ValueError(
                    f"invalid --repo value: {repo!r} "
                    "(use owner/repo or a bare repo name)")
        # Dedupe case-insensitively (and "@alice" vs "alice") so the same
        # person is never fetched twice or double counted in team view.
        authors, seen_authors = [], set()
        for raw in args.authors:
            name = validate_username(raw)
            if name.lower() not in seen_authors:
                seen_authors.add(name.lower())
                authors.append(name)
        by_author = {}
        counts = {}
        for author in authors:
            by_author[author] = sort_prs(fetch(author))
            if args.stats and not (args.markdown or args.csv):
                counts[author] = fetch_counts(author)
    except (ValueError, RuntimeError, urllib.error.URLError, TimeoutError) as exc:
        print(f"pr-tracker: {sanitize_terminal(exc)}", file=sys.stderr)
        return 2

    all_prs = sort_prs([pr for prs in by_author.values() for pr in prs])
    estimates = response_estimates(all_prs)
    shown = filter_by_repo(all_prs, args.repo)
    if args.status:
        shown = [x for x in shown if x.status == args.status]
    if args.queue:
        queue_urls = {x.url for x in review_queue(all_prs)}
        shown = [x for x in shown if x.url in queue_urls]
    if args.alerts:
        shown = [x for x in shown if x.stale_alert in {"stale", "critical"}]

    team = team_stats(by_author) if len(by_author) > 1 else None
    stats = {}
    for author, prs in by_author.items():
        c = counts.get(author, {})
        stats[author] = contributor_stats(prs, c.get("merged"),
                                          c.get("closed_unmerged"))

    if args.csv:
        if args.follow_ups:
            print("pr-tracker: --follow-ups has no effect with --csv; "
                  "use --markdown --follow-ups or --json for drafts",
                  file=sys.stderr)
        print(csv_report(shown), end="")
        return 0

    if args.markdown:
        print(markdown_report(authors, all_prs, shown,
                              follow_ups=args.follow_ups), end="")
        return 0

    if args.json:
        payload = {
            "authors": list(by_author),
            "stats": stats,
            "maintainer_response_estimates": estimates,
            "review_queue": [pr_to_dict(x, estimates)
                             for x in review_queue(all_prs)],
            "pull_requests": [pr_to_dict(x, estimates) for x in shown],
        }
        if team:
            payload["team"] = {"members": team["members"], "team": team["team"]}
        print(json.dumps(payload, indent=2))
        return 0

    label = ", ".join(sanitize_terminal(a) for a in authors)
    print(f"Open PRs for {label}: {len(all_prs)}"
          + (f" (showing {len(shown)})" if len(shown) != len(all_prs) else ""))
    print("Summary:", ", ".join(f"{k}={v}" for k, v in sorted(summary(all_prs).items())) or "none")
    for author in authors:
        s = stats[author]
        line = (f"{sanitize_terminal(author)}: open={s['open']} repos={s['repos']} "
                f"alerts={s['stale_alerts']} queue={s['in_review_queue']} "
                f"avg_merge_probability={s['avg_merge_probability']} "
                f"median_first_response={_fmt_hours(s['median_first_response_hours'])}"
                f" (sample {s['response_sample']})")
        if "merged" in s:
            line += f" merged={s['merged']}"
        if s.get("merge_rate_percent") is not None:
            line += f" merge_rate={s['merge_rate_percent']}%"
        print(line)
    if team:
        t = team["team"]
        print(f"Team: open={t['open']} repos={t['repos']} alerts={t['stale_alerts']} "
              f"queue={t['in_review_queue']}")
    print("Merge probability is a heuristic from visible signals, not a prediction.")
    for x in shown:
        prob = merge_probability(x)
        est = response_estimate_for(x, estimates)
        alert = f" alert={x.stale_alert}" if x.stale_alert != "none" else ""
        who = (f" @{sanitize_terminal(x.author)}"
               if len(by_author) > 1 and x.author else "")
        print(f"[{x.status:17}] {sanitize_terminal(x.repo)}#{x.number} "
              f"({x.age_days}d quiet){who} {sanitize_terminal(x.title)}\n"
              f"  merge_probability={prob['score']}% ({prob['label']}) "
              f"maintainer_response={_fmt_hours(est['median_hours'])} "
              f"[{sanitize_terminal(est['basis'])}]{alert}"
              + (f" follow_up_from={x.next_follow_up}" if x.next_follow_up else "")
              + f"\n  {sanitize_terminal(x.url)}")
        if args.follow_ups:
            print("  --- follow-up draft ---")
            for line in follow_up_draft(x).splitlines():
                print(f"  {sanitize_terminal(line)}")
    return 0


def main(argv=None):
    try:
        return _run(argv)
    except BrokenPipeError:
        # Piping into `head` closed stdout early; exit quietly instead of
        # dumping a traceback.
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except Exception:
            pass
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
