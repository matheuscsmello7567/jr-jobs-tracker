# jr-jobs-tracker

[![CI](https://github.com/matheuscsmello7567/jr-jobs-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/matheuscsmello7567/jr-jobs-tracker/actions/workflows/ci.yml)
[![Scrape](https://github.com/matheuscsmello7567/jr-jobs-tracker/actions/workflows/scrape.yml/badge.svg)](https://github.com/matheuscsmello7567/jr-jobs-tracker/actions/workflows/scrape.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

> **A daily scraper that finds junior, internship and trainee developer openings in Brazilian community job boards and keeps every opening it has ever seen in a versioned CSV, so job seekers get one deduplicated list and its history.**

**Live data:** [`data/jobs.csv`](data/jobs.csv) · **History:** [commits that touched it](https://github.com/matheuscsmello7567/jr-jobs-tracker/commits/main/data/jobs.csv)

## How it works

Every day at 06:17 (Brasília) a GitHub Actions workflow reads the open issues of three community job boards through the official GitHub REST API:

| Board | What it covers |
| --- | --- |
| [backend-br/vagas](https://github.com/backend-br/vagas) | Back-end |
| [frontendbr/vagas](https://github.com/frontendbr/vagas) | Front-end |
| [soujava/vagas-java](https://github.com/soujava/vagas-java) | Java |

It keeps the entry-level openings (labels *Júnior*, *Estágio*, *Estagiário*, *Trainee*, or the same words in the title), merges them into `data/jobs.csv` and commits the file **only when a new opening appeared**. Git is the database: the commit log of the CSV shows the day each opening was first seen.

```text
fetch (HTTP, robots.txt, rate limit)  ->  parse (JSON -> typed issues)  ->  classify  ->  store (CSV, dedup)
```

## Example of the generated history

`data/jobs.csv` after the first run (2026-12-12), first rows:

```csv
key,source,number,level,modality,created_at,first_seen,title,url
backend-br/vagas#12292,backend-br/vagas,12292,junior,remoto,2026-06-23,2026-12-12,[Remoto] Developer ASP.NET/C# Junior/Pleno - Dimensa,https://github.com/backend-br/vagas/issues/12292
backend-br/vagas#12444,backend-br/vagas,12444,junior,remoto,2026-10-13,2026-12-12,[Remoto] Dev java junior - DB1,https://github.com/backend-br/vagas/issues/12444
backend-br/vagas#12453,backend-br/vagas,12453,junior,nao_informado,2026-10-14,2026-12-12,"[Belo Horizonte ou São Paulo, Brasil] Software Engineer, Early Career (For Women in Tech Candidates) na Google",https://github.com/backend-br/vagas/issues/12453
```

| Column | Meaning |
| --- | --- |
| `key` | `owner/repo#issue` — the deduplication key across runs |
| `level` | `junior`, `estagio` (internship) or `trainee` |
| `modality` | `remoto`, `hibrido`, `presencial` or `nao_informado` |
| `created_at` | day the opening was posted on the board |
| `first_seen` | day this tracker first saw it; never rewritten |
| `title`, `url` | the issue title (contacts redacted) and its link |

No author, issue body, e-mail or phone number is stored.

## Stack

- Python 3.12+ with `httpx` — the only runtime dependency
- GitHub REST API — an official, documented interface instead of scraping HTML
- GitHub Actions `schedule` + `workflow_dispatch` — free daily runs; the repository stores the history
- Tests: pytest (100% branch coverage, no network) · Types: mypy `--strict` · Lint: ruff · CI: GitHub Actions

## Run

```bash
uv run jr-jobs-tracker
```

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/). Without a token the GitHub API allows 60 requests/hour, more than one run needs; set `GITHUB_TOKEN` to raise it. Exit code `0` = success, `1` = a source failed or changed format (nothing is written), `2` = bad arguments.

## Test

```bash
uv run pytest
```

## Technical decisions

- **Official API instead of HTML scraping** — the boards are GitHub issues, so the REST API is the documented, allowed way to read them. `api.github.com` has no `robots.txt` (404 = everything allowed under RFC 9309), and the client still checks it before every request with its own RFC 9309 matcher, because `urllib.robotparser` ignores `*`/`$` and longest-match. LinkedIn and boards whose terms forbid automated collection were ruled out.
- **Three layers behind interfaces** — `http/` fetches (timeouts, 1 s between requests, `Link` pagination with a page cap, identifiable User-Agent), `parsing/` turns JSON into typed issues, `store/` writes the CSV. Each source implements the `JobSource` protocol, so a format change breaks only its parser, and a new board is one entry in `config.py`.
- **Fail loud, never write empty** — an empty response from a board, a missing field, a wrong type, a page cap hit or a robots refusal is an error. All sources are fetched before anything is written: if one fails, the run exits `1`, the workflow turns red, GitHub e-mails the owner and the CSV stays untouched.
- **Append-only CSV in git** — deduplicated by `owner/repo#issue`, sorted, written atomically, byte-identical when nothing changed, so the workflow commits only real news and `git log data/jobs.csv` is the timeline. Closed openings are kept on purpose (history, not a live board). CSV was chosen over JSON because GitHub renders it as a table and diffs it line by line.
- **Personal data stays out (LGPD)** — only title, link, level, modality and dates are kept; e-mails and Brazilian phone numbers in titles are redacted. Test fixtures are real API responses with author and body stripped.
- **Least-privilege workflow** — the scrape job runs project code with a read-only `GITHUB_TOKEN`; a separate commit job, the only one allowed to write, runs no project code. Actions are pinned to commit SHAs, uv and pre-commit to exact versions, dependencies by `uv.lock`.
- **Tests without network** — `httpx.MockTransport` plus recorded fixtures, a guard that fails any test opening a socket, 100% branch coverage and a [manual mutation test](docs/mutation-testing.md) proving the tests catch broken code.

## License

[MIT](LICENSE)
