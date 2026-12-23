# pyrateyourmusic

<!-- agent-hint
covers: layout, rules, tests
source: pyrateyourmusic/__init__.py, pyproject.toml
generated: no
verify: python ../.github/scripts/check_examples.py
see: docs/index.md
-->

A reader of rateyourmusic.com pages: charts, artists, releases, and a JSON Lines export.

## Layout

| Path | Role |
| :--- | :--- |
| `pyrateyourmusic/__init__.py` | public names |
| `pyrateyourmusic/transport.py` | session, pause, 503 |
| `pyrateyourmusic/_parse.py`, `_clean.py` | parsers |
| `pyrateyourmusic/models.py` | record types |
| `pyrateyourmusic/charts.py`, `artist.py`, `release.py` | calls |
| `pyrateyourmusic/ids.py` | external ids |
| `pyrateyourmusic/dataset.py` | export |
| `tests/` | fixture tests, and `test_live.py` with the mark `live` |

## Rules

- All requests go through `transport.get_html`.
- A parser raises `PageError` for a reply that is not the expected page. A missing field stays empty.
- A new parser case needs a trimmed fixture in `tests/fixtures/`.

## Test

```bash
uv pip install --prerelease=allow -e ".[test]"
pytest -m "not live"
```

`pytest -m live` sends requests to the site, and needs `PYRATEYOURMUSIC_FLARESOLVERR_URL`.
