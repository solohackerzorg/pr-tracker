<p align="center">
  <img src="docs/logo.svg" alt="PR Tracker logo, branch lines merging into one tracked point with radar ticks" width="640">
</p>

# PR Tracker Pro: GitHub Pull Request Tracker for Open Source Contributors

**Live demo: [solohackerzorg.github.io/pr-tracker](https://solohackerzorg.github.io/pr-tracker/)**: type one GitHub username, or several for team view, and see open pull requests grouped by action priority with merge probability, maintainer response estimates, stale alerts, a review queue and follow-up drafts, right in the browser. No token needed for the web version. The CLI below adds review decision and failing checks for every PR.

[![Tests](https://github.com/solohackerzorg/pr-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/solohackerzorg/pr-tracker/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)

**PR Tracker is a free, open source command line tool that tracks all your open GitHub pull requests across every repository and tells you which ones need attention first.**

If you contribute to open source, your pull requests quickly spread across many projects. One PR has changes requested by a reviewer. Another has failing CI checks. A third is approved and ready to merge. A fourth has gone quiet for a week and nobody has replied. Checking every repository by hand wastes time, and the pull request that needs you today is the easiest one to miss.

PR Tracker solves this problem from your terminal. Give it a GitHub username and it uses the GitHub GraphQL API to list every open pull request by that author, sorted by action priority, so you always know what to fix, follow up, or merge next.

## Why use a pull request tracker?

- **Never miss requested changes.** Reviewer feedback waiting on you is shown first.
- **Catch failing checks early.** Pull requests with failing or errored CI status are flagged before they go stale.
- **Spot approved pull requests.** Approved PRs that look ready to merge are grouped together.
- **Find stale pull requests.** Anything untouched for seven days or more is marked stale.
- **Find ignored pull requests.** PRs with zero comments after three days are marked as no response, so you know where a polite follow up may help.
- **Keep drafts separate.** Draft pull requests are listed last instead of mixing with work that is ready for review.
- **Automate your workflow.** JSON output makes it easy to feed pull request status into scripts, dashboards, cron jobs, and GitHub Actions reports.

## Features

- Tracks open GitHub pull requests for any username across all public repositories
- Sorts pull requests by action priority, then by age
- Detects changes requested, failing checks, merge conflicts, approved, stale, no response, waiting, and draft states
- Filter output by status, for example only stale pull requests
- Filter by repository with `--repo owner/repo` (repeatable, or a bare repo name for any owner), combined with every output format
- JSON output for scripts, dashboards, and automation
- Uses the official GitHub GraphQL API, no web scraping
- Zero runtime dependencies, pure Python standard library
- Works on Windows, macOS, and Linux
- MIT licensed and free to use, modify, and share
- **Pro:** maintainer response estimates (median first response per repo, sample size shown, honest unknown with no data)
- **Pro:** merge probability heuristic with visible factors, never presented as a prediction
- **Pro:** stale alerts (watch, stale, critical) and suggested follow-up dates
- **Pro:** review queue, quietest waiting pull requests first
- **Pro:** contributor stats with merged, closed-unmerged and merge rate
- **Pro:** polite follow-up draft generator, copied or printed for review, never posted automatically
- **Pro:** team view for several usernames at once, in the CLI and the web demo
- **Pro:** Markdown report export (`--markdown`) for weekly contributor updates, wikis and chat posts
- **Pro:** CSV export (`--csv`) for spreadsheets and weekly tracking, with a spreadsheet formula-injection guard on titles, repos and authors
- Approved PRs with merge conflicts get their own `conflicting` status instead of looking ready to merge
- English only, with a proper logo, favicon and social preview

## Pull request statuses explained

PR Tracker assigns exactly one status to every open pull request. Drafts are always classified as `draft` first; the remaining statuses are checked in this priority order, which is also the display order:

| Priority | Status | Meaning |
| --- | --- | --- |
| 1 | `changes-requested` | A reviewer requested changes. This needs your action first. |
| 2 | `checks-failing` | The latest commit has failing or errored status checks. |
| 3 | `conflicting` | The pull request has merge conflicts with its base branch and needs a rebase, even if it is approved. |
| 4 | `ready` | The pull request is approved, checks are not still running, it has no merge conflicts, and it looks ready to merge. |
| 5 | `stale` | No update for seven days or more. |
| 6 | `no-response` | Zero comments and no update for three days or more. |
| 7 | `waiting` | Open and recently active, waiting on reviewers. |
| 8 | `draft` | Draft pull request, not yet ready for review. |

## Installation

PR Tracker requires Python 3.10 or newer.

```bash
git clone https://github.com/solohackerzorg/pr-tracker.git
cd pr-tracker
pip install .
```

## Quick start

Create a fine grained GitHub personal access token with read access to public repositories, set it as an environment variable, and run the tracker with a GitHub username.

Linux and macOS:

```bash
export GITHUB_TOKEN="your-token"
pr-tracker solohackerzorg
```

Windows PowerShell:

```powershell
$env:GITHUB_TOKEN="your-token"
pr-tracker solohackerzorg
```

Replace `solohackerzorg` with any GitHub username to track that contributor's open pull requests.

## Usage

Show all open pull requests sorted by action priority:

```bash
pr-tracker <github-username>
```

Show only stale pull requests that have not been updated in seven days:

```bash
pr-tracker <github-username> --status stale
```

The `--status` filter accepts any status name: `changes-requested`, `checks-failing`, `conflicting`, `ready`, `stale`, `no-response`, `waiting`, or `draft`.

Get JSON output for scripts, dashboards, and automation:

```bash
pr-tracker <github-username> --json
```

Markdown report for a weekly update, wiki or chat post (respects the `--status`, `--queue` and `--alerts` filters, and `--follow-ups` adds the drafts):

```bash
pr-tracker <github-username> --markdown > weekly-pr-report.md
pr-tracker --version
```

CSV export for a spreadsheet or weekly tracking sheet (respects the `--status`, `--queue` and `--alerts` filters, and titles starting with `=`, `+`, `-` or `@` are neutralised so they cannot run as spreadsheet formulas):

```bash
pr-tracker <github-username> --csv > weekly-prs.csv
```

Only the pull requests in specific repositories (repeat `--repo` for
several, or pass a bare repo name to match any owner; it combines with
`--status`, `--queue`, `--alerts` and every output format, while the
summary counts still cover all open pull requests):

```bash
pr-tracker <github-username> --repo owner/project --repo other/tool
pr-tracker <github-username> --repo project --csv > project-prs.csv
```

Team view with the review queue, follow-up drafts and contributor stats:

```bash
pr-tracker alice bob carol --queue --follow-ups --stats
pr-tracker <github-username> --alerts
```

Merge probability is a heuristic from visible signals such as review
decision, checks, quiet time, discussion and diff size. It is an estimate to
help prioritise, not a prediction or guarantee. Maintainer response
estimates are medians of first-response times in the sampled pull requests,
always shown with their sample size.

## Example output

```text
Open PRs for solohackerzorg: 3
Summary: changes-requested=1, no-response=1, ready=1
solohackerzorg: open=3 repos=3 alerts=0 queue=2 avg_merge_probability=48.0 median_first_response=unknown yet (sample 0)
Merge probability is a heuristic from visible signals, not a prediction.
[changes-requested] example/project#42 (2d quiet) Fix parser edge case
  merge_probability=20% (low) maintainer_response=unknown yet [no first-response data in this sample yet]
  https://github.com/example/project/pull/42
[ready            ] example/library#18 (1d quiet) Reject invalid input
  merge_probability=80% (high) maintainer_response=unknown yet [no first-response data in this sample yet]
  https://github.com/example/library/pull/18
[no-response      ] example/tool#7 (4d quiet) Handle empty config
  merge_probability=44% (low) maintainer_response=unknown yet [no first-response data in this sample yet] alert=watch follow_up_from=2026-01-08
  https://github.com/example/tool/pull/7
```

The `d quiet` number is how many days have passed since the pull request was last updated.

## How it works

PR Tracker searches the GitHub GraphQL API for open pull requests by the given author, paging through every result. For each pull request it reads the repository, number, title, URL, draft state, last update time, comment count, review decision, mergeable state, and the status check rollup of the latest commit. It then classifies each pull request into one action status and sorts the list so the pull requests that need you most come first. All open pull requests are returned (GitHub search itself caps at 1,000 results).

Your token is only read from the `GITHUB_TOKEN` environment variable and is only sent to `api.github.com`. Nothing is stored, tracked, or sent anywhere else.

## Who is this for?

- Open source contributors with pull requests open in many repositories
- Maintainers who also contribute to other projects and want one daily status view
- Students and new contributors learning how pull request review cycles work
- Developers who want a simple pull request dashboard in the terminal instead of another web app
- Anyone building automation around GitHub pull request status, stale PR reports, or contributor activity

## Frequently asked questions

### How do I find all my open pull requests on GitHub?

Install PR Tracker, set your `GITHUB_TOKEN`, and run `pr-tracker <your-username>`. It lists every open pull request you have authored across all public repositories, sorted by what needs action first.

### How do I find stale pull requests?

Run `pr-tracker <your-username> --status stale`. Any open pull request with no update for seven days or more is reported as stale, unless it already has a higher priority status such as changes requested or failing checks.

### Does PR Tracker work for other people's pull requests?

Yes. Pass any GitHub username and it tracks that person's open pull requests. This is useful for mentors, team leads, and maintainers watching contributor activity.

### Is a GitHub token required?

For the CLI, yes. The GitHub GraphQL API requires authentication. A fine grained token with read access to public repositories is enough. PR Tracker never asks for write access and never modifies your pull requests.

The [live web demo](https://solohackerzorg.github.io/pr-tracker/) needs no token. It uses the public GitHub REST API from your browser, checks review status for up to 15 pull requests per scan because of unauthenticated rate limits, and does not show failing CI checks. Use the CLI for the full picture.

### Can I use the output in scripts or dashboards?

Yes. Add `--json` to get machine readable output with repository, number, title, URL, status, age in days, comment count, draft state, review decision, check state, merge probability, stale alert and follow-up draft for every pull request. Add `--markdown` instead for a ready to paste report, or `--csv` for a spreadsheet.

## Development

```bash
git clone https://github.com/solohackerzorg/pr-tracker.git
cd pr-tracker
pip install pytest
pytest
```

Contributions are welcome. Bug reports, feature requests, and pull requests that improve pull request tracking, status detection, or output formats are all appreciated. Please open an issue first for larger changes so the direction can be agreed before you write code.

## Roadmap

- Label filters
- GitHub Actions scheduled report
- Configurable stale and no response thresholds

## Related open source tools

More free, open source tools by [Muhammad Naseer](https://github.com/solohackerzorg):

- [LeakLynx secrets scanner](https://github.com/solohackerzorg/leaklynx): open source scanner for finding leaked secrets.
- [OrphanDNS subdomain takeover checker](https://github.com/solohackerzorg/orphandns): open source checker for dangling DNS records that can lead to subdomain takeover.
- [NetDoctor domain health checker](https://github.com/solohackerzorg/netdoctor): checks DNS, email security, TLS and security headers in one command, with category scores and copy-paste fixes.

## License

PR Tracker is open source software released under the [MIT License](LICENSE).

## Author

Built by [Muhammad Naseer](https://github.com/solohackerzorg), an open source contributor working across cyber security, networking, and Linux projects.

---

**Keywords:** GitHub pull request tracker, stale pull request finder, open source contributor tool, pull request dashboard, GitHub CLI tool, Python CLI, developer productivity, code review tracker, failing checks finder, approved pull requests, GitHub GraphQL API, contributor workflow automation.
