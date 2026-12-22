"""Resumable JSONL dataset export for rateyourmusic.com.

Two Hugging Face-publishable configs:

- ``releases`` — one row per release (from charts or discographies), with
  title, artist, year, rating, rating/review counts, genres and descriptors.
- ``artists``  — one row per artist, with the fact table and discography.

Exports are resumable: ids already recorded in a ``.done`` sidecar are skipped,
so an interrupted run continues where it stopped. All network access is polite
(``set_delay``) and per-item failures are logged and skipped, not fatal.
"""
from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Set

from pyrateyourmusic.artist import get_artist
from pyrateyourmusic import transport
from pyrateyourmusic.charts import get_chart
from pyrateyourmusic.transport import set_delay


def _replace(path: Path, text: str) -> None:
    temporary = Path(f"{path}.part")
    with open(temporary, "wb") as fh:
        _append(fh, text.encode("utf-8"))
    os.replace(temporary, path)


def _append(fh, data) -> None:
    """Write ``data`` and wait until it is on disk."""
    fh.write(data)
    fh.flush()
    os.fsync(fh.fileno())


def _read_rows(path: Path) -> List[dict]:
    """The rows of an export. A last line cut by a stop is removed from the file,
    so that its record is fetched again.

    Raises:
        ValueError: another line is not valid JSON.
    """
    if not path.exists():
        return []
    lines = path.read_bytes().split(b"\n")
    last = lines.pop()  # b"" when the file ends with a line break
    rows = []
    for number, line in enumerate(lines, 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError as error:
                raise ValueError(f"{path}: line {number} is not valid JSON") from error
    if last:
        try:
            rows.append(json.loads(last))
            lines.append(last)
        except ValueError:
            pass
        _replace(path, b"".join(line + b"\n" for line in lines).decode("utf-8"))
    return rows


def _drop(jsonl: Path, rows: List[dict], ids: Set[str]) -> List[dict]:
    """Remove the rows of ``ids``; return the rows that stay."""
    if not ids:
        return rows
    kept = [row for row in rows if row["rym_id"] not in ids]
    _replace(jsonl, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept))
    return kept


def _sync_done(done_path: Path, rows: List[dict]) -> Set[str]:
    """Rewrite a ``.done`` file from the rows and return its ids.

    The rows are the record: an id without a row is fetched again, and a cut
    or damaged ``.done`` file does not matter.
    """
    ids = [r["rym_id"] for r in rows]
    _replace(done_path, "".join(f"{i}\n" for i in ids))
    return set(ids)


def _mark_untitled(path: Path, stub) -> None:
    """Record a release that was fetched and has no title, so that it stays."""
    sys.stderr.write(f"\n  release {stub.rym_id} has no title\n")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(stub.rym_id + "\n")


def _marked_untitled(path: Path) -> Set[str]:
    if not path.exists():
        return set()
    return set(path.read_bytes().decode("utf-8", errors="replace").split())


@contextmanager
def _delay(seconds: Optional[float]) -> Iterator[None]:
    """Use ``seconds`` between requests for this block; ``None`` changes nothing."""
    if seconds is None:
        yield
        return
    previous = transport._min_delay
    set_delay(seconds)
    try:
        yield
    finally:
        set_delay(previous)


def export_chart(
    chart_path: str = "/charts/top/album/all-time/",
    out_dir: str = "rym_dataset",
    delay: Optional[float] = None,
) -> Path:
    """Fetch a chart page and append its releases to ``releases.jsonl``.

    Resumable: a release that has a row is not written again, and
    ``releases.done`` lists their ``rym_id``. A row without a title is fetched
    once more when the chart lists that release.

    Returns:
        Path to the written ``releases.jsonl`` file.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jsonl = out / "releases.jsonl"
    done_path = out / "releases.done"
    untitled_path = out / "releases.untitled"
    rows = _read_rows(jsonl)

    with _delay(delay):
        stubs = get_chart(chart_path)
    listed = {stub.rym_id for stub in stubs}
    untitled = {r["rym_id"] for r in rows if not r.get("title")}
    untitled -= _marked_untitled(untitled_path)
    rows = _drop(jsonl, rows, untitled & listed)
    done = _sync_done(done_path, rows)
    with open(jsonl, "a", encoding="utf-8") as fh, open(done_path, "a", encoding="utf-8") as df:
        for n, stub in enumerate(stubs, 1):
            if stub.rym_id in done:
                continue
            _append(fh, json.dumps(stub.as_dict, ensure_ascii=False) + "\n")
            if not stub.title:
                _mark_untitled(untitled_path, stub)
            df.write(stub.rym_id + "\n")
            df.flush()
            done.add(stub.rym_id)
            sys.stderr.write(f"\r  releases {n}/{len(stubs)} ({stub.rym_id})   ")
            sys.stderr.flush()
    sys.stderr.write("\n")
    return jsonl


def export_artists(
    slugs: Iterable[str],
    out_dir: str = "rym_dataset",
    delay: Optional[float] = None,
    with_discography_releases: bool = True,
) -> Path:
    """Fetch each artist slug, append to ``artists.jsonl`` and, optionally,
    append every discography entry to ``releases.jsonl``.

    Resumable: an artist that has a row is not fetched again, unless a release
    of its discography has no row. ``artists.done`` lists the slugs with a row.
    Each row is on disk before the next one, and the releases of an artist
    come before its row. A row without a name or title is dropped only when
    its artist is in ``slugs`` and is therefore fetched again.

    Returns:
        Path to the written ``artists.jsonl`` file.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    a_jsonl = out / "artists.jsonl"
    a_done_path = out / "artists.done"
    r_jsonl = out / "releases.jsonl"
    r_done_path = out / "releases.done"
    untitled_path = out / "releases.untitled"
    slugs = [str(s).strip("/").split("/")[-1] for s in slugs]

    a_rows = _read_rows(a_jsonl)
    r_rows = _read_rows(r_jsonl)
    wanted = set(slugs)
    reopen = {r["rym_id"] for r in a_rows
              if not r.get("name") and r["rym_id"] in wanted}
    untitled: Set[str] = set()
    if with_discography_releases:
        marked = _marked_untitled(untitled_path)
        released = {r["rym_id"] for r in r_rows}
        for row in r_rows:
            if (not row.get("title") and row["rym_id"] not in marked
                    and row.get("artist_id") in wanted):
                untitled.add(row["rym_id"])
                reopen.add(row["artist_id"])
        reopen |= {a["rym_id"] for a in a_rows if a["rym_id"] in wanted and any(
            stub["rym_id"] not in released for stub in a.get("discography", []))}
    a_rows = _drop(a_jsonl, a_rows, reopen)
    r_rows = _drop(r_jsonl, r_rows, untitled)

    a_done = _sync_done(a_done_path, a_rows)
    r_done = _sync_done(r_done_path, r_rows)

    total = len(slugs)
    with open(a_jsonl, "a", encoding="utf-8") as af, \
            open(a_done_path, "a", encoding="utf-8") as adf, \
            open(r_jsonl, "a", encoding="utf-8") as rf, \
            open(r_done_path, "a", encoding="utf-8") as rdf:
        for n, slug in enumerate(slugs, 1):
            if slug in a_done:
                continue
            try:
                with _delay(delay):
                    artist = get_artist(slug)
            except Exception as exc:  # noqa: BLE001 - skip & continue
                sys.stderr.write(f"\n  skip {slug}: {exc}\n")
                continue
            if with_discography_releases:
                for stub in artist.discography:
                    if stub.rym_id in r_done:
                        continue
                    _append(rf, json.dumps(stub.as_dict, ensure_ascii=False) + "\n")
                    if not stub.title:
                        _mark_untitled(untitled_path, stub)
                    rdf.write(stub.rym_id + "\n")
                    rdf.flush()
                    r_done.add(stub.rym_id)
            _append(af, json.dumps(artist.as_dict, ensure_ascii=False) + "\n")
            adf.write(slug + "\n")
            adf.flush()
            a_done.add(slug)
            sys.stderr.write(f"\r  artists {n}/{total} ({slug})   ")
            sys.stderr.flush()
    sys.stderr.write("\n")
    return a_jsonl


def export_jsonl(records: Iterable, path: str) -> Path:
    """Write an iterable of model objects (or dicts) to a JSONL file.

    Each item is serialised via its ``as_dict`` property when present.

    Returns:
        Path to the written file.
    """
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        for rec in records:
            row = rec.as_dict if hasattr(rec, "as_dict") else rec
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return out


def read_dataset(path: str) -> List[dict]:
    """Load an exported JSONL file back into a list of dicts."""
    rows: List[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def dataset_stats(path: str) -> dict:
    """Summarise an exported releases/artists JSONL file."""
    rows = read_dataset(path)
    with_rating = sum(1 for r in rows if r.get("rating") is not None)
    with_genres = sum(1 for r in rows if r.get("primary_genres") or r.get("genres"))
    return {
        "rows": len(rows),
        "with_rating": with_rating,
        "with_genres": with_genres,
    }
