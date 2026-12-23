# Dataset

pyrateyourmusic yields a music release and artist dataset suitable for
entity-resolution, genre-taxonomy, and rating-distribution work, built
entirely from reachable chart and artist pages.

## Pipeline

1. **Crawl** charts and/or artists to JSONL (`export_chart`, `export_artists`).
   The crawl is resumable and rate-limited.
2. **Read back** with `read_dataset`; summarize with `dataset_stats`.
3. **Publish** to the Hub by loading the JSONL into a `datasets.Dataset` and
   calling `push_to_hub` (the `dataset` optional extra installs `datasets`).

```python
from pyrateyourmusic.dataset import export_chart, export_artists, read_dataset

export_chart("/charts/top/album/all-time/", out_dir="rym_dataset", delay=3.0)
export_artists(["radiohead", "portishead"], out_dir="rym_dataset", delay=3.0)

rows = read_dataset("rym_dataset/releases.jsonl")
```

```python
from datasets import Dataset
ds = Dataset.from_list(read_dataset("rym_dataset/releases.jsonl"))
# ds.push_to_hub("you/rateyourmusic", config_name="releases", private=True)
```

## Configs

| Config | Grain | Columns (selected) |
| --- | --- | --- |
| `releases` | one row per release | `rym_id`, `title`, `artist`, `artist_id`, `year`, `rating`, `n_ratings`, `n_reviews`, `primary_genres`, `secondary_genres`, `descriptors`, `release_type` |
| `artists` | one row per artist | `rym_id`, `name`, `formed`, `located`, `genres`, `members`, `aliases`, `related`, `discography` |

Both configs join on the artist slug: `releases.artist_id` equals
`artists.rym_id`. `export_artists(..., with_discography_releases=True)`, the
default, also folds each artist's discography into `releases.jsonl`,
deduplicated by `rym_id`.

## Resumability

A rerun skips the releases and artists that have a row, so an interrupted
crawl continues where it stopped. Each row is on disk (`fsync`) before the
next one. The `.done` sidecars (`releases.done`, `artists.done`) list the ids
that have a row, and each run writes them again from the rows: to fetch a
record again, delete its row.

A last line that a stop cut is removed, and its record is fetched again. A
broken line elsewhere raises `ValueError` with the file and the line number. A
release that has no title after a second fetch keeps its row; its id is in
`releases.untitled`.

A row that is fetched again stays until its new row is on disk in full. A fetch
that fails or a run that stops leaves the old row.

## Failures

`export_artists` writes "skip" to stderr for an artist that cannot be read, and
goes on. An artist that the site does not have (HTTP 404 from the site) is also
skipped, and it is no failure. When no artist was read and at least one failed for another reason,
the run wrote nothing and raises `RuntimeError`. The message gives the number of
failures and names the first artist and its error, which is also the
`__cause__`. The rows of an earlier run stay.

## `export_jsonl`

For ad-hoc dumps, `export_jsonl(records, path)` writes any iterable of model
objects (or dicts) to a JSONL file, serializing each with its `as_dict`.

## Provenance

See [PROVENANCE.md](../PROVENANCE.md) for source, licensing, and
polite-scraping terms.

---
[← IDs](ids.md) · [Home](README.md)