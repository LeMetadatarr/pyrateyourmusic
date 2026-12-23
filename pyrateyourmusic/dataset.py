"""Resumable JSONL dataset export for rateyourmusic.com.

Two Hugging Face-publishable configs:

- ``releases`` — one row per release (from charts or discographies), with
  title, artist, year, rating, rating/review counts, genres and descriptors.
- ``artists``  — one row per artist, with the fact table and discography.

Exports are resumable: ids already recorded in a ``.done`` sidecar are skipped,
so an interrupted run continues where it stopped. All network access is polite
(``set_delay``) and per-item failures are logged and skipped. An artist export
raises when every artist that it asked for fails.
"""
from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Set

import requests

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


def _write(jsonl: Path, rows: List[dict], new: Dict[str, dict]) -> None:
    """Put the rows of ``new``, keyed by ``rym_id``, at the end of the file and
    of ``rows``. A row that has an old one replaces it in one rename, so the old
    row stays until the new one is on disk in full.
    """
    if {row["rym_id"] for row in rows}.isdisjoint(new):
        with open(jsonl, "ab") as fh:
            for row in new.values():
                _append(fh, (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
        rows.extend(new.values())
        return
    rows[:] = [row for row in rows if row["rym_id"] not in new] + list(new.values())
    _replace(jsonl, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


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
    jsonl.touch()
    done = _sync_done(done_path, rows)
    refetch = untitled & listed
    with open(done_path, "a", encoding="utf-8") as df:
        for n, stub in enumerate(stubs, 1):
            if stub.rym_id in done and stub.rym_id not in refetch:
                continue
            _write(jsonl, rows, {stub.rym_id: stub.as_dict})
            if not stub.title:
                _mark_untitled(untitled_path, stub)
            if stub.rym_id not in done:
                df.write(stub.rym_id + "\n")
                df.flush()
                done.add(stub.rym_id)
            refetch.discard(stub.rym_id)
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
    come before its row. A row without a name or title is replaced only when
    its artist is in ``slugs`` and is fetched again; a fetch that fails or a
    run that stops leaves the old rows.

    Returns:
        Path to the written ``artists.jsonl`` file.

    Raises:
        RuntimeError: no artist was read, so the run wrote nothing, and at
            least one failed. The cause is the first error. An artist that the
            site does not have (HTTP 404 from the site) is skipped and is no failure.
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
    untitled: Dict[str, str] = {}  # release id -> its artist
    if with_discography_releases:
        marked = _marked_untitled(untitled_path)
        released = {r["rym_id"] for r in r_rows}
        for row in r_rows:
            if (not row.get("title") and row["rym_id"] not in marked
                    and row.get("artist_id") in wanted):
                untitled[row["rym_id"]] = row["artist_id"]
                reopen.add(row["artist_id"])
        reopen |= {a["rym_id"] for a in a_rows if a["rym_id"] in wanted and any(
            stub["rym_id"] not in released for stub in a.get("discography", []))}

    a_jsonl.touch()
    r_jsonl.touch()
    a_done = _sync_done(a_done_path, a_rows)
    r_done = _sync_done(r_done_path, r_rows)

    total = len(slugs)
    failures = []  # (slug, error) of each artist that could not be read
    read = 0
    with open(a_done_path, "a", encoding="utf-8") as adf, \
            open(r_done_path, "a", encoding="utf-8") as rdf:
        for n, slug in enumerate(slugs, 1):
            if slug in a_done and slug not in reopen:
                continue
            try:
                with _delay(delay):
                    artist = get_artist(slug)
            except Exception as exc:  # noqa: BLE001 - skip & continue
                sys.stderr.write(f"\n  skip {slug}: {exc}\n")
                if not (isinstance(exc, requests.HTTPError)
                        and exc.response.status_code == 404
                        and exc.response.url.startswith(transport.BASE_URL)):
                    failures.append((slug, exc))
                continue
            read += 1
            if with_discography_releases:
                stubs = {stub.rym_id: stub for stub in artist.discography}
                new = {i: stub for i, stub in stubs.items()
                       if i not in r_done or i in untitled}
                for i, stub in new.items():
                    _write(r_jsonl, r_rows, {i: stub.as_dict})
                    if not stub.title:
                        _mark_untitled(untitled_path, stub)
                    if i not in r_done:
                        rdf.write(i + "\n")
                        rdf.flush()
                        r_done.add(i)
                # a release that left the discography keeps its row
                for i, owner in untitled.items():
                    if owner == slug and i not in stubs:
                        with open(untitled_path, "a", encoding="utf-8") as fh:
                            fh.write(i + "\n")
            _write(a_jsonl, a_rows, {slug: artist.as_dict})
            if slug not in a_done:
                adf.write(slug + "\n")
                adf.flush()
                a_done.add(slug)
            reopen.discard(slug)
            sys.stderr.write(f"\r  artists {n}/{total} ({slug})   ")
            sys.stderr.flush()
    sys.stderr.write("\n")
    if failures and not read:
        slug, exc = failures[0]
        raise RuntimeError(f"no artist could be read ({len(failures)} failed); "
                           f"{slug}: {exc}") from exc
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
