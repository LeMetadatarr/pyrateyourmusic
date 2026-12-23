# Transport
<!-- agent-hint
covers: solver, pause, errors
source: pyrateyourmusic/transport.py, pyrateyourmusic/release.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: quickstart.md
-->

`pyrateyourmusic/transport.py` sends each request with a `CloudflareSession` of [unblock_requests](https://github.com/TigreGotico/unblock_requests). The session is made at the first request and kept.

## Settings

| Setting | Effect |
| :--- | :--- |
| `PYRATEYOURMUSIC_FLARESOLVERR_URL` | the address of the FlareSolverr server |
| `PYRATEYOURMUSIC_TRANSPORT` | the mode of the session, which `unblock_requests` reads |
| `set_delay(seconds)` | the least time between two requests, 5 seconds at the start |
| `set_solve_timeout(ms)` | the time for one solve, 120000 at the start, 1000 or more |
| `reset_session()` | makes a new session at the next request |

`flaresolverr_url()` returns the value of the first variable, or `None`. With no solver and no mode, the requests go direct. With `PYRATEYOURMUSIC_TRANSPORT=wayback`, each page comes from the Wayback Machine, so it can be old. The session does not take a saved copy on its own. Only `get_release` does.

## Errors

| Case | Error |
| :--- | :--- |
| The reply is not the page that was asked | `PageError`, a `RuntimeError` |
| Status 503 | an error that is a `requests.HTTPError` and a `RuntimeError` |
| A 503 error page with another status | `RuntimeError` |
| Another HTTP error status | `requests.HTTPError` |
| A release page that is blocked, and no saved copy | `RuntimeError` |
| A Cloudflare block page | `RuntimeError` |

A direct request has a timeout of 130 seconds. A request through the server has the time for one solve and 30 seconds more: 150 seconds at the start.

---
[← Prev](quickstart.md) · [Home](index.md) · [Next →](models.md)
