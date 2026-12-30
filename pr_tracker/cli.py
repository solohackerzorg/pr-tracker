from __future__ import annotations

import argparse
import json
import sys
import urllib.error

from . import __version__
from .core import (contributor_stats, follow_up_draft, markdown_report,
                   merge_probability,
                   pr_to_dict, response_estimate_for, response_estimates,
                   review_queue, sort_prs, summary, team_stats)
from .github import fetch, fetch_counts, validate_username

STATUSES = ["changes-requested", "checks-failing", "ready", "stale",
            "no-response", "waiting", "draft"]


def _fmt_hours(hours):
    if hours is None:
        return "unknown yet"
    if hours < 24:
        return f"about {hours:.0f}h"
    return f"about {hours / 24:.1f}d"


def main(argv=None):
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
    p.add_argument("--status", choices=STATUSES,
                   help="Only show one status, for example stale")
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
            if args.stats:
                counts[author] = fetch_counts(author)
    except (ValueError, RuntimeError, urllib.error.URLError, TimeoutError) as exc:
        print(f"pr-tracker: {exc}", file=sys.stderr)
        return 2

    all_prs = sort_prs([pr for prs in by_author.values() for pr in prs])
    estimates = response_estimates(all_prs)
    shown = all_prs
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

    label = ", ".join(authors)
    print(f"Open PRs for {label}: {len(all_prs)}"
          + (f" (showing {len(shown)})" if len(shown) != len(all_prs) else ""))
    print("Summary:", ", ".join(f"{k}={v}" for k, v in sorted(summary(all_prs).items())) or "none")
    for author in authors:
        s = stats[author]
        line = (f"{author}: open={s['open']} repos={s['repos']} "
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
        who = f" @{x.author}" if len(by_author) > 1 and x.author else ""
        print(f"[{x.status:17}] {x.repo}#{x.number} ({x.age_days}d quiet){who} {x.title}\n"
              f"  merge_probability={prob['score']}% ({prob['label']}) "
              f"maintainer_response={_fmt_hours(est['median_hours'])} "
              f"[{est['basis']}]{alert}"
              + (f" follow_up_from={x.next_follow_up}" if x.next_follow_up else "")
              + f"\n  {x.url}")
        if args.follow_ups:
            print("  --- follow-up draft ---")
            for line in follow_up_draft(x).splitlines():
                print(f"  {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
