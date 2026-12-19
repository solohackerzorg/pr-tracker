# PR Tracker

Open-source contributors often have pull requests spread across many repositories. Some need changes, some have failing checks, some are approved, and some have simply gone quiet. Checking every repository by hand wastes time and makes it easy to miss the one pull request that needs attention today.

PR Tracker solves that problem from the terminal. Give it a GitHub username and it lists every open pull request, grouped by what needs action first.

## What it finds

- Changes requested by a reviewer
- Failing checks
- Approved pull requests that look ready
- Stale pull requests with no update for seven days
- Pull requests with no response after three days
- Draft pull requests

## Install

```bash
git clone https://github.com/solohackerzorg/pr-tracker.git
cd pr-tracker
pip install .
```

## Use

Create a fine-grained GitHub token with read access to public repositories, then run:

```bash
export GITHUB_TOKEN="your-token"
pr-tracker solohackerzorg
```

PowerShell:

```powershell
$env:GITHUB_TOKEN="your-token"
pr-tracker solohackerzorg
```

Only stale pull requests:

```bash
pr-tracker solohackerzorg --status stale
```

JSON output for scripts and dashboards:

```bash
pr-tracker solohackerzorg --json
```

## Example

```text
Open PRs for solohackerzorg: 3
Summary: changes-requested=1, no-response=1, ready=1
[changes-requested] example/project#42 (2d) Fix parser edge case
  https://github.com/example/project/pull/42
[ready            ] example/library#18 (1d) Reject invalid input
  https://github.com/example/library/pull/18
[no-response      ] example/tool#7 (4d) Handle empty config
  https://github.com/example/tool/pull/7
```

## Development

```bash
pip install pytest
pytest
```

## Roadmap

- Follow-up reminders after a configurable number of days
- Repository and label filters
- Markdown report export
- GitHub Actions scheduled report

## License

MIT
