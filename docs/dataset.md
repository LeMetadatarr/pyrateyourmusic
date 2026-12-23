# Dataset
<!-- agent-hint
covers: export to JSON Lines, resume, failures
source: pyrateyourmusic/dataset.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: models.md
-->

`pyrateyourmusic.dataset` writes records to JSON Lines files. The two export calls send requests to Rate Your Music.

```py
from pyrateyourmusic.dataset import export_artists, export_chart

export_chart("/charts/top/album/all-time/", out_dir="rym_dataset", delay=10.0)
export_artists(["radiohead", "portishead"], out_dir="rym_dataset", delay=10.0)
```

| Call | Files in `out_dir` |
| :--- | :--- |
| `export_chart(chart_path, out_dir="rym_dataset", delay=None)` | `releases.jsonl` |
| `export_artists(slugs, out_dir="rym_dataset", delay=None, with_discography_releases=True)` | `artists.jsonl`, and `releases.jsonl` for the releases |

A row is the `as_dict` of a record. `releases.artist_id` is the `rym_id` of the artist row. `delay` is the pause for that run. `None` keeps the pause of the session.

## A second run

A run does not write a record again that has a row. Each row is on disk before the next one. The files `releases.done` and `artists.done` list the ids with a row, and each run writes them again from the rows. To read a record again, delete its row.

A last line that a stop cut is removed, and its record is read again. A broken line in another place raises `ValueError` with the file and the line number. A release without a title is read one more time. If it still has no title, its row stays, and `releases.untitled` lists its id.

## Failures

`export_artists` writes `skip` to stderr for an artist that it cannot read, and goes on. An artist that the site does not have, with status 404, is not a failure. When no artist was read and one or more failed, the call raises `RuntimeError`. `export_chart` raises the error of the chart page.

## Files of your own

This example sends nothing. The records are made up.

```python
import tempfile
from pyrateyourmusic import Artist
from pyrateyourmusic.dataset import dataset_stats, export_jsonl, read_dataset

artists = [Artist(rym_id="made-up", name="Made Up", url="", genres=["Post Bop"])]
with tempfile.TemporaryDirectory() as folder:
    path = export_jsonl(artists, folder + "/artists.jsonl")
    print(read_dataset(str(path))[0]["name"])
    print(dataset_stats(str(path)))
```

```text
Made Up
{'rows': 1, 'with_rating': 0, 'with_genres': 1}
```

---
[← Prev](ids.md) · [Home](index.md)
