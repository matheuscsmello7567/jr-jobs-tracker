# Mutation testing (manual)

A test that has never failed proves nothing. Each mutation below was applied to the
source, the suite was run with `uv run pytest --no-cov` (so a coverage drop could not
count as a kill), and the file was restored and checked byte-for-byte by SHA-256.

Run on 2026-12-12 against 184 tests. 17 of 18 mutations were killed at first; M11 survived,
`test_two_signals_the_narrower_level_wins` was added, and it now kills M11 (188 tests).

| #   | Mutation                                                    | File                         | Killed by (one of)                                                 |
| --- | ----------------------------------------------------------- | ---------------------------- | ------------------------------------------------------------------ |
| M1  | robots: 4xx/5xx decision inverted                           | `http/robots.py`             | `test_robots.py::test_server_error_or_unresolved_status_blocks_everything`, `test_404_allows_everything_and_is_cached` |
| M2  | robots: 5xx treated as "allow everything"                   | `http/robots.py`             | `test_robots.py::test_server_error_or_unresolved_status_blocks_everything[500,503,302]` |
| M3  | robots: 4xx treated as "disallow everything"                | `http/robots.py`             | `test_robots.py::test_404_allows_everything_and_is_cached`         |
| M4  | dedup keeps the last row, losing the earliest `first_seen`  | `store/csv_store.py`         | `test_csv_store.py::test_same_first_seen_keeps_the_first_occurrence` |
| M4b | dedup keeps the first row regardless of `first_seen`        | `store/csv_store.py`         | `test_csv_store.py::test_duplicate_key_keeps_the_earliest_first_seen` |
| M17 | pipeline re-adds openings already in the history            | `pipeline.py`                | `test_pipeline.py::test_merges_every_source_and_reports_new_openings`, `test_cli.py::test_second_run_adds_nothing` |
| M5  | "source returned an empty response" guard removed               | `parsing/github_issues.py`   | `test_parsing.py::test_empty_response_means_the_source_changed`       |
| M6  | pull requests accepted as issues                            | `parsing/github_issues.py`   | `test_parsing.py::test_drops_pull_requests`                        |
| M7  | e-mail redaction removed                                    | `classify.py`                | `test_classify.py::test_redact_removes_personal_contacts`, `test_sources.py::test_redacts_contacts_in_titles` |
| M8  | phone redaction removed                                     | `classify.py`                | `test_classify.py::test_redact_removes_personal_contacts`          |
| M9  | page cap silently truncates instead of raising              | `http/client.py`             | `test_client.py::test_page_cap_raises_instead_of_truncating`       |
| M10 | pagination follows a `next` link to another host            | `http/client.py`             | `test_client.py::test_next_link_to_another_host_is_refused`        |
| M11 | level order: junior checked before estagio/trainee          | `classify.py`                | `test_classify.py::test_two_signals_the_narrower_level_wins` (new) |
| M12 | CSV injection neutralization removed                        | `store/csv_store.py`         | `test_csv_store.py::test_neutralizes_csv_injection`                |
| M13 | a failing source is skipped and the others are saved        | `pipeline.py`                | `test_pipeline.py::test_any_failing_source_means_nothing_is_written` |
| M14 | HTTP timeout removed (`timeout=None`)                       | `http/client.py`             | `test_client.py::test_client_has_explicit_timeouts_and_identifies_itself` |
| M15 | throttle never sleeps                                       | `http/client.py`             | `test_client.py::test_throttle_spaces_requests`                    |
| M16 | robots.txt check skipped before each request                | `http/client.py`             | `test_client.py::test_robots_refusal_stops_before_the_request`     |
| G1  | network guard fixture not autouse                           | `tests/conftest.py`          | `test_network_guard.py` (both tests)                               |

## No test touches the network

`tests/conftest.py` patches `socket.connect`, `connect_ex` and `create_connection` for
every test. To check that this guard is not just there for show, the suite was also run
with a PEP 578 audit hook (`socket.connect`, `socket.getaddrinfo`) that records and blocks
connections below any monkeypatch:

- guard on: 2 attempts, both from `test_network_guard.py`, which tries to connect on purpose;
- guard off (G1): still only those 2 attempts, and both guard tests fail.

No other test opens a socket or resolves a name.
